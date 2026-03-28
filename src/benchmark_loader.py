"""DRG 标杆天数数据模型和加载器"""

from dataclasses import dataclass
from typing import List, Optional, Dict
import csv
import os


@dataclass
class DRGBenchmark:
    """DRG 标杆数据"""
    drg_code: str          # DRG 代码
    drg_name: str          # DRG 名称
    benchmark_days: int    # 标杆住院天数
    avg_cost: float         # 平均费用
    weight: float          # DRG 权重


class BenchmarkLoader:
    """DRG 标杆天数加载器"""

    def __init__(self, csv_path: str):
        self.csv_path = csv_path
        self._benchmarks: Dict[str, DRGBenchmark] = {}
        self._dept_benchmarks: Dict[str, List[DRGBenchmark]] = {}
        self._load()

    def _load(self) -> None:
        """从 CSV 文件加载标杆数据"""
        if not os.path.exists(self.csv_path):
            raise FileNotFoundError(f"标杆数据文件不存在: {self.csv_path}")

        with open(self.csv_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                benchmark = DRGBenchmark(
                    drg_code=row['drg_code'].strip(),
                    drg_name=row['drg_name'].strip(),
                    benchmark_days=int(row['benchmark_days']),
                    avg_cost=float(row['avg_cost']),
                    weight=float(row['weight'])
                )
                self._benchmarks[benchmark.drg_code] = benchmark

                # 按科室分类（从 DRG 名称推断科室）
                dept = self._infer_department(benchmark.drg_name)
                if dept not in self._dept_benchmarks:
                    self._dept_benchmarks[dept] = []
                self._dept_benchmarks[dept].append(benchmark)

    def _infer_department(self, drg_name: str) -> str:
        """从 DRG 名称推断科室"""
        name = drg_name.upper()
        if any(kw in name for kw in ['心脏', '心血管', '冠脉', '心内']):
            return '心内科'
        elif any(kw in name for kw in ['肺', '呼吸', '胸']):
            return '呼吸内科'
        elif any(kw in name for kw in ['脑', '神经', '颅']):
            return '神经内科'
        elif any(kw in name for kw in ['肝', '胆', '胰', '胃肠', '消化']):
            return '消化内科'
        elif any(kw in name for kw in ['肾', '泌尿', '尿路']):
            return '泌尿外科'
        elif any(kw in name for kw in ['骨', '脊柱', '关节', '骨折']):
            return '骨科'
        elif any(kw in name for kw in ['阑尾', '疝', '乳腺', '甲状腺', '胃', '结肠', '直肠']):
            return '普外科'
        elif any(kw in name for kw in ['子宫', '卵巢', '宫颈', '阴道', '妇科']):
            return '妇科'
        elif any(kw in name for kw in ['孕', '产', '分娩', '妊娠']):
            return '产科'
        elif any(kw in name for kw in ['儿', '新生', '婴幼儿']):
            return '儿科'
        elif any(kw in name for kw in ['眼', '耳鼻喉', '喉', '鼻', '耳']):
            return '五官科'
        elif any(kw in name for kw in ['皮肤', '烧伤', '烫']):
            return '皮肤科'
        elif any(kw in name for kw in ['感染', '传染', '艾滋', '结核']):
            return '感染科'
        elif any(kw in name for kw in ['肿瘤', '癌', '化疗', '放疗']):
            return '肿瘤科'
        elif any(kw in name for kw in ['糖尿病', '内分泌', '甲亢', '甲减']):
            return '内分泌科'
        elif any(kw in name for kw in ['精神', '抑郁', '焦虑', '分裂']):
            return '精神科'
        else:
            return '内科'

    def find_benchmark(self, drg_code: str) -> Optional[DRGBenchmark]:
        """查找指定 DRG 的标杆天数"""
        return self._benchmarks.get(drg_code)

    def get_department_benchmarks(self, dept_name: str) -> List[DRGBenchmark]:
        """返回科室相关 DRG 的标杆天数列表"""
        return self._dept_benchmarks.get(dept_name, [])

    def get_all_benchmarks(self) -> List[DRGBenchmark]:
        """返回所有标杆数据"""
        return list(self._benchmarks.values())

    def get_departments(self) -> List[str]:
        """返回所有科室列表"""
        return list(self._dept_benchmarks.keys())
