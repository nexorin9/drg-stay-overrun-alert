"""超转预警引擎 - 核心风险评分"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Dict, Tuple
from datetime import datetime, timedelta

from src.patient_event import Patient, PatientEvent, EventType
from src.benchmark_loader import DRGBenchmark


# 延迟原因枚举
class DelayReason(Enum):
    """导致住院延迟的原因"""
    EXAM_WAIT = "检查等待"           # 检查预约等待
    SURGERY_SCHEDULE = "手术排期"    # 手术室排期
    MEDICATION_STOCKOUT = "药品缺货"  # 药品缺货
    TRANSFER_WAIT = "转科延迟"       # 转科协调
    CONSULTATION_WAIT = "会诊延迟"   # 会诊等待
    BED_WAIT = "床位等待"           # 床位等待
    OTHER = "其他"                  # 其他原因


@dataclass
class EventWithDelay:
    """推动超期的关键事件（含延迟标注）"""
    event: PatientEvent           # 事件对象
    delay_start_time: datetime     # 延迟开始时间
    delay_reason: DelayReason      # 延迟原因
    expected_duration_days: float  # 预期持续天数
    actual_duration_days: float   # 实际持续天数
    excess_days: float = 0.0      # 超出的天数

    @property
    def delay_days(self) -> float:
        """计算延迟天数"""
        return max(0.0, self.actual_duration_days - self.expected_duration_days)


@dataclass
class OverrunAlert:
    """超转预警对象"""
    patient_id: str                      # 患者ID
    patient_name: str                    # 患者姓名
    drg_code: str                        # DRG代码
    drg_name: str                        # DRG名称
    dept_name: str                        # 科室名称
    admission_date: datetime             # 入院日期
    current_day: int                     # 当前住院天数
    benchmark_days: int                  # 标杆天数
    overrun_days: int                    # 超出天数（正数=已超，负数=剩余）
    risk_score: float                    # 风险评分 (0-100)
    risk_level: str                      # 风险等级: high/medium/low
    driver_events: List[EventWithDelay]  # 推动超期的关键事件
    recommendations: List[str] = field(default_factory=list)  # 整改建议（暂空，由后续模块填充）

    def to_dict(self) -> Dict:
        """转换为字典（用于JSON序列化）"""
        return {
            'patient_id': self.patient_id,
            'patient_name': self.patient_name,
            'drg_code': self.drg_code,
            'drg_name': self.drg_name,
            'dept_name': self.dept_name,
            'admission_date': self.admission_date.strftime('%Y-%m-%d'),
            'current_day': self.current_day,
            'benchmark_days': self.benchmark_days,
            'overrun_days': self.overrun_days,
            'risk_score': round(self.risk_score, 1),
            'risk_level': self.risk_level,
            'driver_events': [
                {
                    'event_id': e.event.event_id,
                    'event_type': e.event.event_type.value,
                    'event_time': e.event.event_time.strftime('%Y-%m-%d %H:%M'),
                    'description': e.event.description,
                    'delay_reason': e.delay_reason.value,
                    'delay_days': round(e.delay_days, 1)
                }
                for e in self.driver_events
            ],
            'recommendations': self.recommendations
        }


class AlertEngine:
    """超转预警引擎"""

    # 各事件类型的预期持续天数（天）
    EVENT_EXPECTED_DURATION = {
        EventType.ADMISSION: 0.0,        # 入院当天
        EventType.ORDER: 0.0,            # 医嘱
        EventType.EXAM: 1.0,             # 检查通常1天
        EventType.SURGERY: 2.0,          # 手术+恢复约2天
        EventType.CONSULTATION: 0.5,     # 会诊半天
        EventType.MEDICATION: 1.0,       # 用药疗程1天
        EventType.TRANSFER: 1.0,         # 转科协调1天
        EventType.DISCHARGE: 0.0,        # 出院当天
    }

    # 延迟原因与事件类型的映射
    DELAY_REASON_KEYWORDS = {
        DelayReason.EXAM_WAIT: ['等待', '预约', '排队', '检查'],
        DelayReason.SURGERY_SCHEDULE: ['手术', '排期', '手术室', '等待手术'],
        DelayReason.MEDICATION_STOCKOUT: ['缺货', '缺药', '药品', '药房'],
        DelayReason.TRANSFER_WAIT: ['转科', '转入', '转出'],
        DelayReason.CONSULTATION_WAIT: ['会诊', '等待会诊'],
        DelayReason.BED_WAIT: ['床位', '等待床位'],
    }

    # 风险等级阈值
    RISK_THRESHOLDS = {
        'high': 70.0,      # >= 70 高危
        'medium': 40.0,    # >= 40 中危
        'low': 0.0         # < 40 低危
    }

    def __init__(self):
        pass

    def calculate_overrun_days(self, patient: Patient, benchmark: DRGBenchmark, reference_date: datetime = None) -> int:
        """计算超出天数（正数=已超期，负数=剩余天数）"""
        if reference_date is None:
            reference_date = datetime.now()

        current_days = patient.get_days_since_admission(reference_date)
        return current_days - benchmark.benchmark_days

    def calculate_risk_score(self, patient: Patient, benchmark: DRGBenchmark, current_date: datetime = None) -> float:
        """
        计算超转风险评分 (0-100)

        考虑因素：
        - 剩余天数占比（越少越危险）
        - 待执行事件数量（越多越危险）
        - 事件预期耗时（越长越危险）
        - 延迟事件数量和延迟程度
        """
        if current_date is None:
            current_date = datetime.now()

        current_days = patient.get_days_since_admission(current_date)
        benchmark_days = benchmark.benchmark_days

        # 已超期情况
        if current_days >= benchmark_days:
            overrun = current_days - benchmark_days
            # 基础分 = 50 + 超期天数 * 10，上限100
            base_score = min(100.0, 50.0 + overrun * 10.0)
        else:
            remaining = benchmark_days - current_days
            # 剩余天数越少，风险越高
            # 剩余 3 天内：高分；剩余超过 5 天：低分
            if remaining <= 1:
                base_score = 80.0
            elif remaining <= 3:
                base_score = 60.0
            elif remaining <= 5:
                base_score = 40.0
            else:
                base_score = 20.0

        # 分析事件时间线，计算延迟因子
        timeline = patient.get_event_timeline()
        if not timeline:
            return base_score

        # 计算延迟因子
        delay_factor = self._calculate_delay_factor(timeline, current_date)

        # 待执行事件因子
        pending_factor = self._calculate_pending_factor(timeline, current_date)

        # 综合风险评分
        # 基础分占主导(0.8)，延迟因子和待执行因子作为调整项
        risk_score = base_score * 0.8 + delay_factor * 15 + pending_factor * 5

        return min(100.0, max(0.0, risk_score))

    def _calculate_delay_factor(self, timeline: List[PatientEvent], current_date: datetime) -> float:
        """计算延迟因子 (0-1)"""
        if len(timeline) < 2:
            return 0.0

        # 查找可能导致延迟的事件序列
        delays: List[Tuple[PatientEvent, PatientEvent, DelayReason]] = []

        for i in range(len(timeline) - 1):
            current_event = timeline[i]
            next_event = timeline[i + 1]

            # 计算相邻事件的时间间隔
            interval = (next_event.event_time - current_event.event_time).total_seconds() / 86400  # 转换为天

            # 如果间隔超过预期持续时间，可能存在延迟
            expected_duration = self.EVENT_EXPECTED_DURATION.get(current_event.event_type, 1.0)

            if interval > expected_duration * 1.5:  # 超过预期的1.5倍认为是延迟
                delay_reason = self._infer_delay_reason(current_event)
                delays.append((current_event, next_event, delay_reason))

        if not delays:
            return 0.0

        # 延迟因子 = 延迟事件数 / 总事件数，上限为1
        return min(1.0, len(delays) / max(1, len(timeline) - 1))

    def _calculate_pending_factor(self, timeline: List[PatientEvent], current_date: datetime) -> float:
        """计算待执行事件因子 (0-1)"""
        # 筛选出当前时间之后的事件（未发生的）
        pending_events = [e for e in timeline if e.event_time > current_date]

        if not pending_events:
            return 0.0

        # 预计需要的时间
        total_expected_days = sum(
            self.EVENT_EXPECTED_DURATION.get(e.event_type, 1.0)
            for e in pending_events
        )

        # 待执行事件因子，最高为1
        return min(1.0, total_expected_days / 5.0)  # 假设5天为警戒线

    def _infer_delay_reason(self, event: PatientEvent) -> DelayReason:
        """从事件描述推断延迟原因"""
        desc = event.description.upper()

        for reason, keywords in self.DELAY_REASON_KEYWORDS.items():
            if any(kw.upper() in desc for kw in keywords):
                return reason

        return DelayReason.OTHER

    def identify_driver_events(self, patient: Patient, current_date: datetime = None) -> List[EventWithDelay]:
        """
        识别推动超期的关键事件（含延迟原因标注）

        分析患者事件时间线，识别：
        1. 已经发生的延迟事件（超过预期持续时间）
        2. 正在等待的事件（还未发生）
        """
        if current_date is None:
            current_date = datetime.now()

        timeline = patient.get_event_timeline()
        driver_events: List[EventWithDelay] = []

        if len(timeline) < 2:
            return driver_events

        for i in range(len(timeline) - 1):
            current_event = timeline[i]
            next_event = timeline[i + 1]

            expected_duration = self.EVENT_EXPECTED_DURATION.get(current_event.event_type, 1.0)
            actual_duration = (next_event.event_time - current_event.event_time).total_seconds() / 86400

            # 如果实际持续时间超过预期，说明有延迟
            if actual_duration > expected_duration * 1.5:
                delay_reason = self._infer_delay_reason(current_event)
                excess = actual_duration - expected_duration

                driver_events.append(EventWithDelay(
                    event=current_event,
                    delay_start_time=current_event.event_time,
                    delay_reason=delay_reason,
                    expected_duration_days=expected_duration,
                    actual_duration_days=actual_duration,
                    excess_days=excess
                ))

        return driver_events

    def is_overrun_risk(self, patient: Patient, benchmark: DRGBenchmark, threshold_days: int = 3, current_date: datetime = None) -> bool:
        """
        判断是否进入预警窗口（距离超期不足 threshold_days）

        Returns:
            True 如果剩余天数 <= threshold_days，或已超期
        """
        if current_date is None:
            current_date = datetime.now()

        overrun_days = self.calculate_overrun_days(patient, benchmark, current_date)

        # overrun_days > 0 表示已超期
        # overrun_days < 0 表示剩余 |overrun_days| 天
        # 预警条件：剩余天数 <= threshold_days
        return -overrun_days <= threshold_days if overrun_days < 0 else True

    def _determine_risk_level(self, risk_score: float) -> str:
        """根据风险评分确定风险等级"""
        if risk_score >= self.RISK_THRESHOLDS['high']:
            return 'high'
        elif risk_score >= self.RISK_THRESHOLDS['medium']:
            return 'medium'
        else:
            return 'low'

    def generate_alert(self, patient: Patient, benchmark: DRGBenchmark, current_date: datetime = None) -> OverrunAlert:
        """
        生成单条预警对象

        Returns:
            OverrunAlert 预警对象
        """
        if current_date is None:
            current_date = datetime.now()

        current_day = patient.get_days_since_admission(current_date)
        benchmark_days = benchmark.benchmark_days
        overrun_days = self.calculate_overrun_days(patient, benchmark, current_date)
        risk_score = self.calculate_risk_score(patient, benchmark, current_date)
        risk_level = self._determine_risk_level(risk_score)
        driver_events = self.identify_driver_events(patient, current_date)

        return OverrunAlert(
            patient_id=patient.patient_id,
            patient_name=patient.name,
            drg_code=patient.drg_code,
            drg_name=patient.drg_name,
            dept_name=patient.dept_name,
            admission_date=patient.admission_date,
            current_day=current_day,
            benchmark_days=benchmark_days,
            overrun_days=overrun_days,
            risk_score=risk_score,
            risk_level=risk_level,
            driver_events=driver_events,
            recommendations=[]
        )

    def scan_all_patients(
        self,
        patients: List[Patient],
        benchmarks: Dict[str, DRGBenchmark],
        current_date: datetime = None,
        threshold_days: int = 3
    ) -> List[OverrunAlert]:
        """
        批量扫描所有患者，生成预警列表

        Args:
            patients: 患者列表
            benchmarks: DRG 标杆数据字典 {drg_code: benchmark}
            current_date: 参考日期，默认为当前时间
            threshold_days: 预警阈值天数（距离超期不足此天数时触发预警）

        Returns:
            OverrunAlert 列表（仅包含触发预警的患者）
        """
        if current_date is None:
            current_date = datetime.now()

        alerts: List[OverrunAlert] = []

        for patient in patients:
            # 获取该患者的 DRG 标杆数据
            benchmark = benchmarks.get(patient.drg_code)
            if not benchmark:
                continue  # 跳过无法匹配标杆的患者

            # 判断是否进入预警窗口
            if self.is_overrun_risk(patient, benchmark, threshold_days, current_date):
                alert = self.generate_alert(patient, benchmark, current_date)
                alerts.append(alert)

        return alerts


@dataclass
class AlertSummary:
    """预警摘要"""
    total_alerts: int                        # 预警总数
    high_risk_count: int                      # 高危预警数
    medium_risk_count: int                    # 中危预警数
    low_risk_count: int                       # 低危预警数
    dept_distribution: Dict[str, int]         # 科室分布 {科室名: 数量}
    drg_distribution: Dict[str, int]          # DRG类型分布 {DRG代码: 数量}
    avg_risk_score: float                     # 平均风险评分

    def to_dict(self) -> Dict:
        """转换为字典（用于JSON序列化）"""
        return {
            'total_alerts': self.total_alerts,
            'high_risk_count': self.high_risk_count,
            'medium_risk_count': self.medium_risk_count,
            'low_risk_count': self.low_risk_count,
            'dept_distribution': self.dept_distribution,
            'drg_distribution': self.drg_distribution,
            'avg_risk_score': round(self.avg_risk_score, 1)
        }


def sort_alerts_by_risk(alerts: List[OverrunAlert]) -> List[OverrunAlert]:
    """
    按风险评分降序排列预警列表

    Args:
        alerts: 预警列表

    Returns:
        按风险评分降序排列的新列表
    """
    return sorted(alerts, key=lambda a: a.risk_score, reverse=True)


def filter_alerts_by_dept(alerts: List[OverrunAlert], dept_name: str) -> List[OverrunAlert]:
    """
    按科室筛选预警

    Args:
        alerts: 预警列表
        dept_name: 科室名称（支持模糊匹配）

    Returns:
        筛选后的预警列表
    """
    dept_lower = dept_name.lower()
    return [a for a in alerts if dept_lower in a.dept_name.lower()]


def filter_alerts_by_drg(alerts: List[OverrunAlert], drg_code: str) -> List[OverrunAlert]:
    """
    按 DRG 代码筛选预警

    Args:
        alerts: 预警列表
        drg_code: DRG 代码

    Returns:
        筛选后的预警列表
    """
    return [a for a in alerts if a.drg_code == drg_code]


def generate_summary(alerts: List[OverrunAlert]) -> AlertSummary:
    """
    生成预警摘要

    Args:
        alerts: 预警列表

    Returns:
        AlertSummary 预警摘要对象
    """
    if not alerts:
        return AlertSummary(
            total_alerts=0,
            high_risk_count=0,
            medium_risk_count=0,
            low_risk_count=0,
            dept_distribution={},
            drg_distribution={},
            avg_risk_score=0.0
        )

    # 统计风险等级分布
    high_risk_count = sum(1 for a in alerts if a.risk_level == 'high')
    medium_risk_count = sum(1 for a in alerts if a.risk_level == 'medium')
    low_risk_count = sum(1 for a in alerts if a.risk_level == 'low')

    # 科室分布
    dept_distribution: Dict[str, int] = {}
    for a in alerts:
        dept_distribution[a.dept_name] = dept_distribution.get(a.dept_name, 0) + 1

    # DRG 类型分布
    drg_distribution: Dict[str, int] = {}
    for a in alerts:
        drg_distribution[a.drg_code] = drg_distribution.get(a.drg_code, 0) + 1

    # 平均风险评分
    avg_risk_score = sum(a.risk_score for a in alerts) / len(alerts)

    return AlertSummary(
        total_alerts=len(alerts),
        high_risk_count=high_risk_count,
        medium_risk_count=medium_risk_count,
        low_risk_count=low_risk_count,
        dept_distribution=dept_distribution,
        drg_distribution=drg_distribution,
        avg_risk_score=avg_risk_score
    )


# 导出主要类和函数
__all__ = ['AlertEngine', 'OverrunAlert', 'EventWithDelay', 'DelayReason', 'AlertSummary', 'sort_alerts_by_risk', 'filter_alerts_by_dept', 'filter_alerts_by_drg', 'generate_summary']