"""模拟患者住院事件数据生成器"""

import csv
import random
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass, field

from patient_event import EventType, PatientEvent, Patient


# DRG类型分类：手术 vs 非手术
SURGICAL_DRGS = {
    'BT11', 'BT21', 'BT23',  # 心脏介入
    'GT11', 'GT21', 'GT31', 'GT41',  # 胃肠手术
    'HT11', 'HT21', 'HT31',  # 肝胆手术
    'JT21', 'JT31', 'JT41',  # 乳腺/甲状腺
    'KT11', 'KT21', 'KT31', 'KT41',  # 骨科手术
    'LT11', 'LT21', 'LT31',  # 妇科手术
    'NT11', 'NT31',  # 神经外科
    'OT11', 'OT21',  # 胸外科
    'UT11', 'UT21', 'UT31',  # 泌尿外科
    'VT11', 'VT21', 'VT31',  # 眼科/耳鼻喉
}

# 各科室名称映射
DEPT_MAPPING = {
    'B': '心内科', 'F': '呼吸内科', 'G': '普外科',
    'H': '肝胆外科', 'J': '乳腺外科', 'K': '骨科',
    'L': '妇产科', 'M': '新生儿科', 'N': '神经外科',
    'O': '胸外科', 'P': '内分泌科', 'Q': '神经内科',
    'R': '精神科', 'S': '消化内科', 'T': '感染科',
    'U': '泌尿外科', 'V': '眼科',
}

# 延迟原因
DELAY_REASONS = ['检查等待', '手术排期', '药品缺货', '会诊等待', '床位等待', '转运延迟']


@dataclass
class DelayInfo:
    """延迟信息"""
    event_id: str
    delay_start: datetime
    delay_reason: str
    delay_days: int


class PatientSimulator:
    """患者住院事件模拟器"""

    def __init__(self, seed: Optional[int] = None):
        """初始化模拟器

        Args:
            seed: 随机种子，用于重现性
        """
        if seed is not None:
            random.seed(seed)
        self.event_counter = 0
        self.patient_counter = 0

    def _new_event_id(self) -> str:
        """生成唯一事件ID"""
        self.event_counter += 1
        return f"E{self.event_counter:05d}"

    def _new_patient_id(self) -> str:
        """生成唯一患者ID"""
        self.patient_counter += 1
        return f"P{self.patient_counter:03d}"

    def _get_dept_by_drg(self, drg_code: str) -> str:
        """从DRG代码推断科室"""
        prefix = drg_code[0] if drg_code else 'G'
        return DEPT_MAPPING.get(prefix, '普外科')

    def _generate_patient_name(self, patient_id: str) -> str:
        """生成患者姓名"""
        surnames = ['张', '王', '李', '刘', '陈', '杨', '黄', '赵', '周', '吴',
                    '徐', '孙', '马', '朱', '胡', '郭', '何', '林', '高', '罗']
        given = ['伟', '芳', '娜', '敏', '静', '丽', '强', '磊', '军', '洋',
                 '勇', '艳', '杰', '涛', '明', '超', '秀英', '桂英', '建华', '志强']
        return random.choice(surnames) + random.choice(given)

    def _generate_base_events(self, patient_id: str, drg_code: str,
                               dept_name: str, admission_date: datetime,
                               drg_name: str, is_overrun: bool,
                               overrun_days: int = 0) -> Tuple[List[PatientEvent], List[DelayInfo]]:
        """生成基础事件序列（不包含延迟）

        Returns:
            (事件列表, 延迟信息列表)
        """
        events = []
        delays = []
        current_time = admission_date

        # 1. 入院事件 (里程碑)
        admission_event = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.ADMISSION,
            event_time=current_time,
            drg_code=drg_code,
            dept_name=dept_name,
            description=f"患者入院，诊断{drg_name}",
            cost=random.uniform(300, 800),
            is_milestone=True
        )
        events.append(admission_event)

        # 2. 入院后常规医嘱
        current_time = self._add_hours(current_time, random.randint(1, 3))
        order_event = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.ORDER,
            event_time=current_time,
            drg_code=drg_code,
            dept_name=dept_name,
            description="下达入院常规医嘱",
            cost=random.uniform(50, 150),
            is_milestone=False
        )
        events.append(order_event)

        # 3. 入院后检查
        current_time = self._add_hours(current_time, random.randint(2, 6))
        exam_event = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.EXAM,
            event_time=current_time,
            drg_code=drg_code,
            dept_name=dept_name,
            description="完成入院常规检查",
            cost=random.uniform(200, 600),
            is_milestone=False
        )
        events.append(exam_event)

        return events, delays

    def _generate_surgical_events(self, events: List[PatientEvent],
                                  delays: List[DelayInfo], patient_id: str,
                                  drg_code: str, dept_name: str,
                                  admission_date: datetime,
                                  base_duration_days: int,
                                  is_overrun: bool, overrun_days: int) -> Tuple[List[PatientEvent], datetime]:
        """为手术患者生成事件序列"""
        current_time = admission_date

        # 入院
        current_time = self._add_days(current_time, 1)

        # 会诊
        consultation_event = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.CONSULTATION,
            event_time=current_time,
            drg_code=drg_code,
            dept_name=dept_name,
            description="术前会诊",
            cost=random.uniform(100, 300),
            is_milestone=False
        )
        events.append(consultation_event)
        current_time = self._add_hours(current_time, random.randint(24, 48))

        # 手术前用药
        med_event1 = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.MEDICATION,
            event_time=current_time,
            drg_code=drg_code,
            dept_name=dept_name,
            description="术前用药准备",
            cost=random.uniform(50, 200),
            is_milestone=False
        )
        events.append(med_event1)
        current_time = self._add_hours(current_time, random.randint(2, 8))

        # 手术 (里程碑)
        surgery_date = current_time
        surgery_event = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.SURGERY,
            event_time=surgery_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description=f"行{drg_code}相关手术",
            cost=random.uniform(5000, 20000),
            is_milestone=True
        )
        events.append(surgery_event)

        if is_overrun and '手术排期' in DELAY_REASONS:
            # 添加手术延迟
            delay_days = min(overrun_days, random.randint(2, 5))
            delay_info = DelayInfo(
                event_id=surgery_event.event_id,
                delay_start=surgery_date,
                delay_reason='手术排期',
                delay_days=delay_days
            )
            delays.append(delay_info)
            surgery_date = self._add_days(surgery_date, delay_days)

        current_time = surgery_date

        # 术后用药和恢复
        for i in range(random.randint(2, 4)):
            current_time = self._add_days(current_time, 1)
            recovery_event = PatientEvent(
                event_id=self._new_event_id(),
                patient_id=patient_id,
                event_type=EventType.MEDICATION,
                event_time=current_time,
                drg_code=drg_code,
                dept_name=dept_name,
                description=f"术后恢复期用药 #{i+1}",
                cost=random.uniform(100, 400),
                is_milestone=False
            )
            events.append(recovery_event)

        # 出院前检查
        current_time = self._add_days(current_time, 1)
        discharge_exam = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.EXAM,
            event_time=current_time,
            drg_code=drg_code,
            dept_name=dept_name,
            description="出院前检查",
            cost=random.uniform(200, 500),
            is_milestone=False
        )
        events.append(discharge_exam)

        # 出院 (里程碑)
        discharge_date = current_time + timedelta(hours=random.randint(4, 12))
        discharge_event = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.DISCHARGE,
            event_time=discharge_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description="患者出院",
            cost=0,
            is_milestone=True
        )
        events.append(discharge_event)

        return events, discharge_date

    def _generate_non_surgical_events(self, events: List[PatientEvent],
                                       delays: List[DelayInfo], patient_id: str,
                                       drg_code: str, dept_name: str,
                                       admission_date: datetime,
                                       base_duration_days: int,
                                       is_overrun: bool, overrun_days: int) -> Tuple[List[PatientEvent], datetime]:
        """为非手术患者生成事件序列"""
        current_time = admission_date

        # 每天的用药和检查
        exam_count = 0
        med_count = 0

        for day in range(1, base_duration_days + overrun_days + 1):
            current_time = self._add_days(admission_date, day)

            # 每日查房医嘱
            daily_order = PatientEvent(
                event_id=self._new_event_id(),
                patient_id=patient_id,
                event_type=EventType.ORDER,
                event_time=current_time,
                drg_code=drg_code,
                dept_name=dept_name,
                description=f"第{day}天查房医嘱",
                cost=random.uniform(30, 100),
                is_milestone=False
            )
            events.append(daily_order)

            # 用药
            med_count += 1
            med_event = PatientEvent(
                event_id=self._new_event_id(),
                patient_id=patient_id,
                event_type=EventType.MEDICATION,
                event_time=current_time + timedelta(hours=random.randint(1, 3)),
                drg_code=drg_code,
                dept_name=dept_name,
                description=f"每日用药 #{med_count}",
                cost=random.uniform(50, 200),
                is_milestone=False
            )
            events.append(med_event)

            # 隔天检查
            if day % 2 == 0:
                exam_count += 1
                exam_event = PatientEvent(
                    event_id=self._new_event_id(),
                    patient_id=patient_id,
                    event_type=EventType.EXAM,
                    event_time=current_time + timedelta(hours=random.randint(4, 8)),
                    drg_code=drg_code,
                    dept_name=dept_name,
                    description=f"定期检查 #{exam_count}",
                    cost=random.uniform(150, 400),
                    is_milestone=False
                )
                events.append(exam_event)

                # 如果超期，可能有检查等待延迟
                if is_overrun and day >= base_duration_days and random.random() < 0.3:
                    delay_info = DelayInfo(
                        event_id=exam_event.event_id,
                        delay_start=exam_event.event_time,
                        delay_reason='检查等待',
                        delay_days=random.randint(1, 3)
                    )
                    delays.append(delay_info)

            # 必要时会诊
            if day == random.randint(2, 4) and day <= base_duration_days:
                current_time = self._add_days(admission_date, day)
                consult_event = PatientEvent(
                    event_id=self._new_event_id(),
                    patient_id=patient_id,
                    event_type=EventType.CONSULTATION,
                    event_time=current_time + timedelta(hours=random.randint(9, 12)),
                    drg_code=drg_code,
                    dept_name=dept_name,
                    description="专科会诊",
                    cost=random.uniform(100, 250),
                    is_milestone=False
                )
                events.append(consult_event)

        # 出院 (里程碑)
        discharge_date = self._add_days(admission_date, base_duration_days + overrun_days)
        discharge_event = PatientEvent(
            event_id=self._new_event_id(),
            patient_id=patient_id,
            event_type=EventType.DISCHARGE,
            event_time=discharge_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description="患者出院",
            cost=0,
            is_milestone=True
        )
        events.append(discharge_event)

        return events, discharge_date

    def _generate_events_by_drg_type(self, patient_id: str, drg_code: str,
                                      dept_name: str, admission_date: datetime,
                                      drg_name: str, base_duration_days: int,
                                      is_overrun: bool, overrun_days: int) -> Tuple[List[PatientEvent], List[DelayInfo], datetime]:
        """根据DRG类型生成不同的事件序列

        Returns:
            (事件列表, 延迟信息列表, 出院时间)
        """
        events, delays = self._generate_base_events(
            patient_id, drg_code, dept_name, admission_date, drg_name, is_overrun, overrun_days
        )

        # 入院后开始计时
        current_time = admission_date + timedelta(days=1)

        if drg_code in SURGICAL_DRGS:
            events, discharge_date = self._generate_surgical_events(
                events, delays, patient_id, drg_code, dept_name,
                admission_date, base_duration_days, is_overrun, overrun_days
            )
        else:
            events, discharge_date = self._generate_non_surgical_events(
                events, delays, patient_id, drg_code, dept_name,
                admission_date, base_duration_days, is_overrun, overrun_days
            )

        return events, delays, discharge_date

    def generate_patient(self, drg_code: str, dept_name: str = None,
                         admission_date: datetime = None,
                         force_overrun: bool = None) -> Patient:
        """生成单个患者模拟数据

        Args:
            drg_code: DRG代码
            dept_name: 科室名称（可选，自动从DRG推断）
            admission_date: 入院日期（可选，默认今天-7天）
            force_overrun: 是否强制超期（None=随机，约30%概率超期）

        Returns:
            Patient 对象
        """
        # 推断科室
        if dept_name is None:
            dept_name = self._get_dept_by_drg(drg_code)

        # 默认入院日期为7天前
        if admission_date is None:
            days_ago = random.randint(3, 15)
            admission_date = datetime.now() - timedelta(days=days_ago)

        # 获取DRG名称
        drg_names = {
            'BT11': '急性心肌梗死合并心源性休克经皮冠状动脉介入治疗',
            'BT21': '急性心肌梗死经皮冠状动脉介入治疗',
            'BT23': '心绞痛经皮冠状动脉介入治疗',
            'BT31': '充血性心力衰竭',
            'BT41': '心律失常及心脏传导障碍',
            'FT13': '呼吸系统感染及炎症',
            'FT21': '慢性阻塞性肺疾病急性加重',
            'FT31': '支气管肺炎',
            'FT41': '胸腔积液',
            'GT11': '胃切除术',
            'GT21': '结肠切除术',
            'GT31': '阑尾切除术',
            'GT41': '腹股沟疝修补术',
            'HT11': '胆囊切除术',
            'HT21': '胆总管探查术',
            'HT31': '胰体尾切除术',
            'JT21': '乳腺癌根治术',
            'JT31': '甲状腺切除术',
            'JT41': '乳腺切除术',
            'KT11': '膝关节置换术',
            'KT21': '髋关节置换术',
            'KT31': '脊柱手术',
            'KT41': '骨折切开复位内固定术',
            'LT11': '子宫切除术',
            'LT21': '卵巢切除术',
            'LT31': '剖宫产术',
            'MT11': '新生儿呼吸窘迫综合征',
            'MT21': '新生儿肺炎',
            'MT31': '新生儿黄疸',
            'NT11': '脑出血开颅手术',
            'NT21': '脑梗死静脉溶栓',
            'NT31': '颅内肿瘤切除术',
            'OT11': '肺癌切除术',
            'OT21': '食管癌手术',
            'PT11': '糖尿病足治疗',
            'PT21': '甲状腺功能亢进',
            'PT31': '糖尿病',
            'QT11': '细菌性脑膜炎',
            'QT21': '病毒性脑炎',
            'RT11': '精神分裂症',
            'RT21': '抑郁症',
            'RT31': '双相情感障碍',
            'ST11': '急性胰腺炎',
            'ST21': '肝硬化失代偿期',
            'UT11': '肾结石手术',
            'UT21': '肾切除术',
            'UT31': '前列腺增生手术',
            'VT11': '白内障超声乳化术',
            'VT21': '青光眼手术',
            'VT31': '鼻腔手术',
        }
        drg_name = drg_names.get(drg_code, drg_code)

        # 获取标杆天数（用于计算超期）
        benchmark_days_map = {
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
        benchmark_days = benchmark_days_map.get(drg_code, 10)

        # 决定是否超期（约30%概率）
        if force_overrun is None:
            is_overrun = random.random() < 0.30
        else:
            is_overrun = force_overrun

        # 计算超期天数
        overrun_days = 0
        if is_overrun:
            overrun_days = random.randint(1, min(8, benchmark_days))

        # 生成事件
        events, delays, discharge_date = self._generate_events_by_drg_type(
            patient_id=self._new_patient_id(),
            drg_code=drg_code,
            dept_name=dept_name,
            admission_date=admission_date,
            drg_name=drg_name,
            base_duration_days=benchmark_days,
            is_overrun=is_overrun,
            overrun_days=overrun_days
        )

        patient_id = events[0].patient_id

        # 创建患者对象
        patient = Patient(
            patient_id=patient_id,
            name=self._generate_patient_name(patient_id),
            admission_date=admission_date,
            drg_code=drg_code,
            drg_name=drg_name,
            dept_name=dept_name,
            events=events,
            expected_discharge=admission_date + timedelta(days=benchmark_days),
            actual_discharge=discharge_date if is_overrun else None
        )

        return patient

    def generate_population(self, n: int, drg_distribution: Dict[str, float] = None) -> List[Patient]:
        """生成N个患者的批量数据

        Args:
            n: 患者数量
            drg_distribution: DRG分布权重字典，默认为均匀分布

        Returns:
            患者列表
        """
        if drg_distribution is None:
            # 默认DRG分布（覆盖多个科室）
            drg_distribution = {
                # 心脏 (B)
                'BT21': 0.08, 'BT31': 0.06,
                # 呼吸 (F)
                'FT21': 0.08, 'FT13': 0.05,
                # 胃肠 (G)
                'GT21': 0.06, 'GT11': 0.04, 'GT31': 0.05,
                # 肝胆 (H)
                'HT11': 0.05, 'HT21': 0.04,
                # 乳腺/甲状腺 (J)
                'JT31': 0.05, 'JT21': 0.04,
                # 骨科 (K)
                'KT21': 0.06, 'KT31': 0.05, 'KT41': 0.04,
                # 妇产 (L)
                'LT11': 0.04, 'LT31': 0.05,
                # 神内 (Q)
                'QT11': 0.04, 'QT21': 0.04,
                # 内分泌 (P)
                'PT31': 0.05, 'PT21': 0.04,
                # 泌尿 (U)
                'UT11': 0.04, 'UT21': 0.04,
            }

        patients = []
        drg_codes = list(drg_distribution.keys())
        weights = list(drg_distribution.values())

        for _ in range(n):
            # 按权重随机选择DRG
            drg_code = random.choices(drg_codes, weights=weights, k=1)[0]
            patient = self.generate_patient(drg_code)
            patients.append(patient)

        return patients

    def save_to_csv(self, patients: List[Patient], filepath: str) -> None:
        """保存模拟数据到CSV文件

        Args:
            patients: 患者列表
            filepath: 输出文件路径
        """
        fieldnames = [
            'event_id', 'patient_id', 'patient_name', 'event_type',
            'event_time', 'drg_code', 'drg_name', 'dept_name',
            'description', 'cost', 'is_milestone'
        ]

        with open(filepath, mode='w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for patient in patients:
                for event in patient.get_event_timeline():
                    writer.writerow({
                        'event_id': event.event_id,
                        'patient_id': event.patient_id,
                        'patient_name': patient.name,
                        'event_type': event.event_type.value,
                        'event_time': event.event_time.strftime('%Y-%m-%d %H:%M:%S'),
                        'drg_code': event.drg_code,
                        'drg_name': patient.drg_name,
                        'dept_name': event.dept_name,
                        'description': event.description,
                        'cost': event.cost,
                        'is_milestone': 'true' if event.is_milestone else 'false'
                    })

    def _add_hours(self, dt: datetime, hours: int) -> datetime:
        """添加小时"""
        return dt + timedelta(hours=hours)

    def _add_days(self, dt: datetime, days: int) -> datetime:
        """添加天"""
        return dt + timedelta(days=days)


def main():
    """主函数：生成示例数据"""
    simulator = PatientSimulator(seed=42)

    # 生成30个患者
    patients = simulator.generate_population(30)

    # 统计超期情况
    from benchmark_loader import BenchmarkLoader
    loader = BenchmarkLoader('data/drg_benchmark_days.csv')

    overrun_count = 0
    for p in patients:
        benchmark = loader.find_benchmark(p.drg_code)
        if benchmark:
            days = p.get_days_since_admission()
            if days > benchmark.benchmark_days:
                overrun_count += 1

    print(f"生成了 {len(patients)} 个患者，其中 {overrun_count} 个超期 ({overrun_count/len(patients)*100:.1f}%)")

    # 保存到CSV
    simulator.save_to_csv(patients, 'data/patient_events.csv')
    print(f"数据已保存到 data/patient_events.csv")


if __name__ == '__main__':
    main()