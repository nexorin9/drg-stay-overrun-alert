"""内置示例数据 - 用于 dry-run 和 demo 模式"""

from datetime import datetime, timedelta
from typing import List, Dict, Any
from src.patient_event import EventType, PatientEvent, Patient
from src.benchmark_loader import DRGBenchmark


# 内置 DRG 标杆数据
DEMO_BENCHMARKS: Dict[str, DRGBenchmark] = {
    'BT25': DRGBenchmark(drg_code='BT25', drg_name='冠脉支架植入', benchmark_days=7, avg_cost=28000, weight=3.5),
    'GT35': DRGBenchmark(drg_code='GT35', drg_name='结肠镜息肉切除', benchmark_days=5, avg_cost=8500, weight=1.8),
    'KT15': DRGBenchmark(drg_code='KT15', drg_name='髋关节置换', benchmark_days=12, avg_cost=35000, weight=4.2),
    'LU25': DRGBenchmark(drg_code='LU25', drg_name='腹腔镜胆囊切除', benchmark_days=4, avg_cost=12000, weight=2.0),
    'QT35': DRGBenchmark(drg_code='QT35', drg_name='脑梗死溶栓治疗', benchmark_days=10, avg_cost=15000, weight=3.0),
}


def _create_demo_patient(
    patient_id: str,
    name: str,
    drg_code: str,
    drg_name: str,
    dept_name: str,
    admission_date: datetime,
    overrun_days: int,
    risk_level: str,
    delay_reasons: List[str]
) -> Patient:
    """创建演示用患者数据

    Args:
        patient_id: 患者ID
        name: 患者姓名
        drg_code: DRG代码
        drg_name: DRG名称
        dept_name: 科室名称
        admission_date: 入院日期
        overrun_days: 超期天数（正数=已超期，负数=距离超期还剩天数）
        risk_level: 风险等级 (high/medium/low)
        delay_reasons: 延迟原因列表
    """
    events = []
    current_date = admission_date
    benchmark = DEMO_BENCHMARKS.get(drg_code)
    total_days = benchmark.benchmark_days + overrun_days if benchmark else total_days

    # 1. 入院事件 (里程碑)
    admission = PatientEvent(
        event_id=f'{patient_id}-E001',
        patient_id=patient_id,
        event_type=EventType.ADMISSION,
        event_time=current_date,
        drg_code=drg_code,
        dept_name=dept_name,
        description=f'{name}入院',
        cost=0,
        is_milestone=True
    )
    events.append(admission)

    # 2. 入院检查
    current_date += timedelta(days=1)
    exam = PatientEvent(
        event_id=f'{patient_id}-E002',
        patient_id=patient_id,
        event_type=EventType.EXAM,
        event_time=current_date,
        drg_code=drg_code,
        dept_name=dept_name,
        description='入院常规检查（血常规、生化、凝血）',
        cost=800,
        is_milestone=False
    )
    events.append(exam)

    # 3. 医嘱
    current_date += timedelta(hours=4)
    order = PatientEvent(
        event_id=f'{patient_id}-E003',
        patient_id=patient_id,
        event_type=EventType.ORDER,
        event_time=current_date,
        drg_code=drg_code,
        dept_name=dept_name,
        description='长期医嘱：二级护理，低脂饮食',
        cost=0,
        is_milestone=False
    )
    events.append(order)

    # 手术相关事件（针对手术 DRG）
    if '支架' in drg_name or '置换' in drg_name or '切除' in drg_name:
        # 4. 术前检查（延迟）
        current_date += timedelta(days=1)
        pre_op_exam = PatientEvent(
            event_id=f'{patient_id}-E004',
            patient_id=patient_id,
            event_type=EventType.EXAM,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description='术前检查（超声心动图）' if '支架' in drg_name else '术前检查（影像学评估）',
            cost=1200,
            is_milestone=False
        )
        events.append(pre_op_exam)

        # 延迟：检查等待
        if '检查等待' in delay_reasons or '检查' in delay_reasons:
            current_date += timedelta(days=1)
            delay_event = PatientEvent(
                event_id=f'{patient_id}-E005',
                patient_id=patient_id,
                event_type=EventType.EXAM,
                event_time=current_date,
                drg_code=drg_code,
                dept_name=dept_name,
                description='【延迟】等待超声心动图报告 - 检查设备排队',
                cost=0,
                is_milestone=False
            )
            events.append(delay_event)

        # 5. 手术
        current_date += timedelta(days=1)
        surgery = PatientEvent(
            event_id=f'{patient_id}-E006',
            patient_id=patient_id,
            event_type=EventType.SURGERY,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description=f'{drg_name}术' if '支架' not in drg_name else '冠脉支架植入术',
            cost=15000 if '支架' in drg_name else 8000,
            is_milestone=True
        )
        events.append(surgery)

        # 延迟：手术排期
        if '手术排期' in delay_reasons or '排期' in delay_reasons:
            current_date += timedelta(days=1)
            delay_event = PatientEvent(
                event_id=f'{patient_id}-E007',
                patient_id=patient_id,
                event_type=EventType.SURGERY,
                event_time=current_date,
                drg_code=drg_code,
                dept_name=dept_name,
                description='【延迟】等待手术室排期 - 手术间紧张',
                cost=0,
                is_milestone=False
            )
            events.append(delay_event)

        # 6. 术后用药
        current_date += timedelta(days=1)
        medication = PatientEvent(
            event_id=f'{patient_id}-E008',
            patient_id=patient_id,
            event_type=EventType.MEDICATION,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description='术后抗血小板聚集治疗（氯吡格雷+阿司匹林）' if '支架' in drg_name else '术后抗感染治疗',
            cost=500,
            is_milestone=False
        )
        events.append(medication)

    # 非手术患者：药物治疗事件
    if '脑梗' in drg_name or '溶栓' in drg_name:
        # 4. 溶栓治疗（里程碑）
        current_date += timedelta(days=2)
        thrombolysis = PatientEvent(
            event_id=f'{patient_id}-E004',
            patient_id=patient_id,
            event_type=EventType.MEDICATION,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description='阿替普酶溶栓治疗',
            cost=8500,
            is_milestone=True
        )
        events.append(thrombolysis)

        # 5. 延迟：会诊等待
        if '会诊' in delay_reasons:
            current_date += timedelta(days=2)
            delay_event = PatientEvent(
                event_id=f'{patient_id}-E005',
                patient_id=patient_id,
                event_type=EventType.CONSULTATION,
                event_time=current_date,
                drg_code=drg_code,
                dept_name=dept_name,
                description='【延迟】等待神经内科会诊 - 会诊排队',
                cost=0,
                is_milestone=False
            )
            events.append(delay_event)

        # 6. 康复评估
        current_date += timedelta(days=2)
        consultation = PatientEvent(
            event_id=f'{patient_id}-E006',
            patient_id=patient_id,
            event_type=EventType.CONSULTATION,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description='康复医学科会诊 - 评估肢体功能',
            cost=200,
            is_milestone=False
        )
        events.append(consultation)

    # 7. 延迟：药品缺货
    if '药品' in delay_reasons or '缺货' in delay_reasons:
        current_date += timedelta(days=1)
        med_delay = PatientEvent(
            event_id=f'{patient_id}-E010' if len(events) < 10 else f'{patient_id}-E010',
            patient_id=patient_id,
            event_type=EventType.MEDICATION,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description='【延迟】特殊抗生素缺货 - 等待药剂科协调调货',
            cost=0,
            is_milestone=False
        )
        events.append(med_delay)

    # 8. 延迟：转科
    if '转科' in delay_reasons:
        current_date += timedelta(days=1)
        transfer = PatientEvent(
            event_id=f'{patient_id}-E011',
            patient_id=patient_id,
            event_type=EventType.TRANSFER,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description='【延迟】等待ICU床位 - 病房床位紧张',
            cost=0,
            is_milestone=False
        )
        events.append(transfer)

    # 填充剩余天数的事件
    remaining_days = total_days - (current_date - admission_date).days
    if remaining_days > 3:
        current_date += timedelta(days=remaining_days - 3)
        daily_check = PatientEvent(
            event_id=f'{patient_id}-E020',
            patient_id=patient_id,
            event_type=EventType.ORDER,
            event_time=current_date,
            drg_code=drg_code,
            dept_name=dept_name,
            description='每日查房 - 生命体征平稳',
            cost=0,
            is_milestone=False
        )
        events.append(daily_check)

    # 创建患者对象
    patient = Patient(
        patient_id=patient_id,
        name=name,
        admission_date=admission_date,
        drg_code=drg_code,
        drg_name=drg_name,
        dept_name=dept_name,
        events=events
    )

    return patient


def get_demo_patients() -> List[Patient]:
    """获取5个演示用患者数据

    设计：
    - 患者1：高危超期（已超期3天，高风险评分）
    - 患者2：中危超期（已超期1天，中风险评分）
    - 患者3：低危预警（距离超期还剩2天，低风险评分）
    - 患者4：高危超期（超期5天，手术排期延迟）
    - 患者5：正常（在标杆天数内）
    """
    base_date = datetime(2026, 3, 20)  # 入院日期设为稍早于当前

    patients = [
        # 患者1：高危超期 - 冠脉支架植入，超期3天
        _create_demo_patient(
            patient_id='D001',
            name='张伟强',
            drg_code='BT25',
            drg_name='冠脉支架植入',
            dept_name='心内科',
            admission_date=base_date - timedelta(days=10),
            overrun_days=3,  # 已超期3天
            risk_level='high',
            delay_reasons=['检查等待']
        ),

        # 患者2：中危超期 - 结肠镜息肉切除，超期1天
        _create_demo_patient(
            patient_id='D002',
            name='王丽娜',
            drg_code='GT35',
            drg_name='结肠镜息肉切除',
            dept_name='消化内科',
            admission_date=base_date - timedelta(days=6),
            overrun_days=1,  # 已超期1天
            risk_level='medium',
            delay_reasons=['药品缺货']
        ),

        # 患者3：低危预警 - 髋关节置换，距离超期还剩2天
        _create_demo_patient(
            patient_id='D003',
            name='李建国',
            drg_code='KT15',
            drg_name='髋关节置换',
            dept_name='骨科',
            admission_date=base_date - timedelta(days=10),
            overrun_days=-2,  # 距离超期还剩2天
            risk_level='low',
            delay_reasons=['手术排期']
        ),

        # 患者4：高危超期 - 腹腔镜胆囊切除，超期5天
        _create_demo_patient(
            patient_id='D004',
            name='刘秀英',
            drg_code='LU25',
            drg_name='腹腔镜胆囊切除',
            dept_name='普外科',
            admission_date=base_date - timedelta(days=9),
            overrun_days=5,  # 已超期5天
            risk_level='high',
            delay_reasons=['手术排期', '检查等待']
        ),

        # 患者5：正常 - 脑梗死溶栓治疗，在标杆天数内
        _create_demo_patient(
            patient_id='D005',
            name='陈志明',
            drg_code='QT35',
            drg_name='脑梗死溶栓治疗',
            dept_name='神经内科',
            admission_date=base_date - timedelta(days=7),
            overrun_days=-3,  # 距离超期还剩3天，仍安全
            risk_level='low',
            delay_reasons=[]
        ),
    ]

    return patients


def get_demo_benchmarks() -> Dict[str, DRGBenchmark]:
    """获取演示用 DRG 标杆数据"""
    return DEMO_BENCHMARKS


def get_demo_benchmark_list() -> List[DRGBenchmark]:
    """获取演示用 DRG 标杆数据列表"""
    return list(DEMO_BENCHMARKS.values())
