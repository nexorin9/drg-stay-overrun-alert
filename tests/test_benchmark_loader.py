"""BenchmarkLoader 单元测试"""

import os
import sys
import tempfile
import csv
import shutil

# 添加 src 目录到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from benchmark_loader import BenchmarkLoader, DRGBenchmark


def create_test_csv(dirpath: str) -> str:
    """创建测试用 CSV 文件，返回文件路径"""
    filepath = os.path.join(dirpath, 'test_benchmarks.csv')
    data = [
        {'drg_code': 'BT11', 'drg_name': '急性心肌梗死心脏支架介入治疗', 'benchmark_days': '8', 'avg_cost': '28500', 'weight': '3.2'},
        {'drg_code': 'FT21', 'drg_name': '慢性阻塞性肺疾病急性加重', 'benchmark_days': '10', 'avg_cost': '16500', 'weight': '2.4'},
        {'drg_code': 'GT31', 'drg_name': '急性阑尾炎阑尾切除术', 'benchmark_days': '6', 'avg_cost': '12000', 'weight': '1.8'},
        {'drg_code': 'KT21', 'drg_name': '髋关节骨关节炎髋关节置换术', 'benchmark_days': '15', 'avg_cost': '52000', 'weight': '5.8'},
    ]
    with open(filepath, mode='w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['drg_code', 'drg_name', 'benchmark_days', 'avg_cost', 'weight'])
        writer.writeheader()
        writer.writerows(data)
    return filepath


class TestDRGBenchmark:
    """DRGBenchmark 数据类测试"""

    def test_drg_benchmark_creation(self):
        """测试 DRGBenchmark 创建"""
        benchmark = DRGBenchmark(
            drg_code='BT11',
            drg_name='急性心肌梗死心脏支架介入治疗',
            benchmark_days=8,
            avg_cost=28500.0,
            weight=3.2
        )
        assert benchmark.drg_code == 'BT11'
        assert benchmark.drg_name == '急性心肌梗死心脏支架介入治疗'
        assert benchmark.benchmark_days == 8
        assert benchmark.avg_cost == 28500.0
        assert benchmark.weight == 3.2


class TestBenchmarkLoader:
    """BenchmarkLoader 测试"""

    def test_load_benchmarks(self):
        """测试加载标杆数据"""
        tmpdir = tempfile.mkdtemp()
        try:
            csv_path = create_test_csv(tmpdir)
            loader = BenchmarkLoader(csv_path)
            benchmarks = loader.get_all_benchmarks()
            assert len(benchmarks) == 4
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_find_benchmark(self):
        """测试查找指定 DRG"""
        tmpdir = tempfile.mkdtemp()
        try:
            csv_path = create_test_csv(tmpdir)
            loader = BenchmarkLoader(csv_path)
            result = loader.find_benchmark('BT11')
            assert result is not None
            assert result.drg_code == 'BT11'
            assert result.benchmark_days == 8

            # 测试不存在的 DRG
            not_found = loader.find_benchmark('INVALID')
            assert not_found is None
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_get_department_benchmarks(self):
        """测试按科室查询"""
        tmpdir = tempfile.mkdtemp()
        try:
            csv_path = create_test_csv(tmpdir)
            loader = BenchmarkLoader(csv_path)
            dept_benchmarks = loader.get_department_benchmarks('心内科')
            assert len(dept_benchmarks) >= 1
            assert any(b.drg_code == 'BT11' for b in dept_benchmarks)
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_department_inference(self):
        """测试科室推断"""
        tmpdir = tempfile.mkdtemp()
        try:
            csv_path = create_test_csv(tmpdir)
            loader = BenchmarkLoader(csv_path)

            # 心内科 (BT11 包含 "心脏")
            assert '心内科' in loader.get_departments()
            # 呼吸内科 (FT21 包含 "呼吸")
            assert '呼吸内科' in loader.get_departments()
            # 普外科 (GT31 包含 "阑尾")
            assert '普外科' in loader.get_departments()
            # 骨科 (KT21 包含 "髋关节")
            assert '骨科' in loader.get_departments()
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_file_not_found(self):
        """测试文件不存在时抛出异常"""
        try:
            loader = BenchmarkLoader('/nonexistent/path.csv')
            assert False, "应该抛出 FileNotFoundError"
        except FileNotFoundError:
            pass


if __name__ == '__main__':
    pytest = __import__('pytest').main
    pytest([__file__, '-v'])
