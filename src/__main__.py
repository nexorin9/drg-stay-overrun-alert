"""
DRG 住院天数超转预警引擎 - Python CLI 入口

供 TypeScript CLI 通过 subprocess 调用，输出 JSON 格式结果。
支持：单患者扫描、批量扫描、配置管理。
"""

import sys
import os
import json
import argparse
from datetime import datetime
from typing import Optional, Dict, Any, List

# 确保 src 目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.benchmark_loader import BenchmarkLoader
from src.patient_event import PatientEventRepository
from src.alert_engine import (
    AlertEngine,
    sort_alerts_by_risk,
    filter_alerts_by_dept,
    filter_alerts_by_drg,
    generate_summary
)
from src.recommendation_generator import RecommendationGenerator
from src.report_generator import ReportGenerator, ReportConfig
from src.demo_data import get_demo_patients, get_demo_benchmarks, get_demo_benchmark_list
from src.export_utils import (
    export_alerts_to_csv,
    export_alerts_to_json,
    export_alerts_to_markdown,
    generate_default_filename
)
from src.dashboard_generator import DashboardGenerator
from src.department_report import generate_dept_report, get_all_departments, DepartmentDailyReport


# 默认数据路径（相对于项目根目录）
DEFAULT_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
DEFAULT_DRG_BENCHMARK_PATH = os.path.join(DEFAULT_DATA_DIR, 'drg_benchmark_days.csv')
DEFAULT_PATIENT_EVENTS_PATH = os.path.join(DEFAULT_DATA_DIR, 'patient_events.csv')


class DRGAlertCLI:
    """DRG 预警引擎 CLI 桥接层"""

    def __init__(self, drg_path: str = None, patient_path: str = None, demo_mode: bool = False):
        self.drg_path = drg_path or DEFAULT_DRG_BENCHMARK_PATH
        self.patient_path = patient_path or DEFAULT_PATIENT_EVENTS_PATH
        self.demo_mode = demo_mode
        self.alert_engine = AlertEngine()
        self.rec_generator = RecommendationGenerator()
        self.report_generator = ReportGenerator(ReportConfig(use_llm=False))  # 默认使用模板模式
        self._benchmarks: Optional[Dict] = None
        self._patients: Optional[List] = None

    def _load_data(self) -> None:
        """加载数据和标杆数据（惰性加载）"""
        if self.demo_mode:
            # Demo 模式：使用内置示例数据
            if self._benchmarks is None:
                demo_benchmarks = get_demo_benchmarks()
                self._benchmarks = demo_benchmarks
            if self._patients is None:
                self._patients = get_demo_patients()
        else:
            # 正常模式：从 CSV 文件加载
            if self._benchmarks is None:
                bench_loader = BenchmarkLoader(self.drg_path)
                self._benchmarks = {b.drg_code: b for b in bench_loader.get_all_benchmarks()}

            if self._patients is None:
                repo = PatientEventRepository(self.patient_path)
                self._patients = repo.get_all_patients()

    def scan_patient(
        self,
        patient_id: str,
        date_str: str = None,
        threshold_days: int = 3,
        include_narrative: bool = False
    ) -> Dict[str, Any]:
        """
        扫描单个患者的预警信息

        Args:
            patient_id: 患者ID
            date_str: 参考日期 (YYYY-MM-DD)
            threshold_days: 预警阈值天数
            include_narrative: 是否包含 LLM 叙述

        Returns:
            JSON 格式的预警结果
        """
        try:
            self._load_data()

            # 解析日期
            ref_date = datetime.strptime(date_str, '%Y-%m-%d') if date_str else datetime.now()

            # 查找患者
            patient = None
            for p in self._patients:
                if p.patient_id == patient_id:
                    patient = p
                    break

            if patient is None:
                return {
                    'error': f'Patient not found: {patient_id}'
                }

            # 获取标杆
            benchmark = self._benchmarks.get(patient.drg_code)
            if not benchmark:
                return {
                    'error': f'Benchmark not found for DRG: {patient.drg_code}'
                }

            # 生成预警
            alert = self.alert_engine.generate_alert(patient, benchmark, ref_date)

            # 判断是否在预警窗口
            in_alert_window = self.alert_engine.is_overrun_risk(patient, benchmark, threshold_days, ref_date)

            # 生成整改建议
            recommendations = self.rec_generator.generate_recommendations(alert)
            ranked_recs = self.rec_generator.rank_recommendations(recommendations)
            alert.recommendations = [r.text for r in ranked_recs]

            if include_narrative:
                # 生成 LLM 叙述
                alert_with_narrative = self.report_generator.generate_alert_with_narrative(alert, ranked_recs)
                result = alert_with_narrative
            else:
                result = alert.to_dict()

            result['in_alert_window'] = in_alert_window
            return result

        except FileNotFoundError as e:
            return {
                'error': f'Data file not found: {str(e)}'
            }
        except Exception as e:
            return {
                'error': f'Error processing patient {patient_id}: {str(e)}'
            }

    def scan_all(
        self,
        date_str: str = None,
        threshold_days: int = 3,
        dept_filter: str = None,
        drg_filter: str = None,
        sort_by: str = 'risk',
        include_narrative: bool = False
    ) -> Dict[str, Any]:
        """
        批量扫描所有患者

        Args:
            date_str: 参考日期 (YYYY-MM-DD)
            threshold_days: 预警阈值天数
            dept_filter: 科室筛选（可选）
            drg_filter: DRG 筛选（可选）
            sort_by: 排序方式 (risk/date/dept)
            include_narrative: 是否包含 LLM 叙述摘要

        Returns:
            JSON 格式的批量预警结果
        """
        try:
            self._load_data()

            # 解析日期
            ref_date = datetime.strptime(date_str, '%Y-%m-%d') if date_str else datetime.now()

            # 批量扫描
            alerts = self.alert_engine.scan_all_patients(
                self._patients,
                self._benchmarks,
                ref_date,
                threshold_days
            )

            # 筛选
            if dept_filter:
                alerts = filter_alerts_by_dept(alerts, dept_filter)
            if drg_filter:
                alerts = filter_alerts_by_drg(alerts, drg_filter)

            # 排序
            if sort_by == 'risk':
                alerts = sort_alerts_by_risk(alerts)
            elif sort_by == 'date':
                alerts = sorted(alerts, key=lambda a: a.admission_date)
            elif sort_by == 'dept':
                alerts = sorted(alerts, key=lambda a: a.dept_name)

            # 为每个预警添加整改建议
            for alert in alerts:
                recommendations = self.rec_generator.generate_recommendations(alert)
                ranked_recs = self.rec_generator.rank_recommendations(recommendations)
                alert.recommendations = [r.text for r in ranked_recs]

            # 生成摘要
            summary = generate_summary(alerts)

            if include_narrative:
                # 生成带叙述的完整报告
                result = self.report_generator.generate_batch_with_narrative(alerts)
            else:
                result = {
                    'alerts': [alert.to_dict() for alert in alerts],
                    'summary': summary.to_dict()
                }

            return result

        except FileNotFoundError as e:
            return {
                'alerts': [],
                'summary': {},
                'error': f'Data file not found: {str(e)}'
            }
        except Exception as e:
            return {
                'alerts': [],
                'summary': {},
                'error': f'Batch scan error: {str(e)}'
            }

    def get_config(self) -> Dict[str, Any]:
        """获取当前配置"""
        return {
            'drg_data_path': self.drg_path,
            'patient_data_path': self.patient_path,
            'drg_benchmark_path': DEFAULT_DRG_BENCHMARK_PATH,
            'patient_events_path': DEFAULT_PATIENT_EVENTS_PATH
        }

    def set_config(self, drg_path: str = None, patient_path: str = None) -> Dict[str, Any]:
        """设置配置（仅修改实例配置，不持久化）"""
        try:
            if drg_path:
                if not os.path.exists(drg_path):
                    return {'success': False, 'error': f'DRG data file does not exist: {drg_path}'}
                self.drg_path = drg_path
                self._benchmarks = None  # 重置缓存

            if patient_path:
                if not os.path.exists(patient_path):
                    return {'success': False, 'error': f'Patient events data file does not exist: {patient_path}'}
                self.patient_path = patient_path
                self._patients = None  # 重置缓存

            return {
                'success': True,
                'message': 'Config updated',
                'drg_data_path': self.drg_path,
                'patient_data_path': self.patient_path
            }
        except Exception as e:
            return {'success': False, 'error': str(e)}


def main():
    """命令行入口"""
    parser = argparse.ArgumentParser(
        description='DRG 住院天数超转预警引擎 - Python CLI',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    subparsers = parser.add_subparsers(dest='command', help='子命令')

    # scan-patient 子命令
    scan_patient_parser = subparsers.add_parser(
        'scan-patient',
        help='扫描单个患者'
    )
    scan_patient_parser.add_argument('--patient-id', required=True, help='患者ID')
    scan_patient_parser.add_argument('--drg-data', default=None, help='DRG 数据路径（可选，使用默认路径）')
    scan_patient_parser.add_argument('--patient-data', default=None, help='患者事件数据路径（可选，使用默认路径）')
    scan_patient_parser.add_argument('--date', help='参考日期 (YYYY-MM-DD)')
    scan_patient_parser.add_argument(
        '--threshold',
        type=int,
        default=3,
        help='预警阈值天数（距离超期不足此天数时触发预警）'
    )
    scan_patient_parser.add_argument(
        '--narrative',
        action='store_true',
        help='生成 LLM 叙述性分析报告'
    )
    scan_patient_parser.add_argument(
        '--demo',
        action='store_true',
        help='使用内置示例数据运行（无需准备数据文件）'
    )

    # scan-all 子命令
    scan_all_parser = subparsers.add_parser(
        'scan-all',
        help='批量扫描所有患者'
    )
    scan_all_parser.add_argument('--drg-data', default=None, help='DRG 数据路径（可选，使用默认路径）')
    scan_all_parser.add_argument('--patient-data', default=None, help='患者事件数据路径（可选，使用默认路径）')
    scan_all_parser.add_argument('--date', help='参考日期 (YYYY-MM-DD)')
    scan_all_parser.add_argument(
        '--threshold',
        type=int,
        default=3,
        help='预警阈值天数'
    )
    scan_all_parser.add_argument('--dept', help='按科室筛选')
    scan_all_parser.add_argument('--drg', help='按 DRG 代码筛选')
    scan_all_parser.add_argument(
        '--sort',
        choices=['risk', 'date', 'dept'],
        default='risk',
        help='排序方式'
    )
    scan_all_parser.add_argument(
        '--narrative',
        action='store_true',
        help='生成 LLM 叙述性分析报告'
    )
    scan_all_parser.add_argument(
        '--demo',
        action='store_true',
        help='使用内置示例数据运行（无需准备数据文件）'
    )

    # config 子命令
    config_parser = subparsers.add_parser(
        'config',
        help='配置管理'
    )
    config_parser.add_argument('--show', action='store_true', help='显示当前配置')
    config_parser.add_argument(
        '--set',
        nargs=2,
        metavar=('KEY', 'VALUE'),
        help='设置配置项'
    )
    config_parser.add_argument('--drg-path', help='DRG 数据路径')
    config_parser.add_argument('--patient-path', help='患者事件数据路径')

    # export-alerts 子命令
    export_parser = subparsers.add_parser(
        'export-alerts',
        help='导出预警报告'
    )
    export_parser.add_argument(
        '--format',
        choices=['csv', 'json', 'markdown'],
        default='csv',
        help='导出格式 (默认: csv)'
    )
    export_parser.add_argument(
        '--output',
        '-o',
        help='输出文件路径（默认: alerts_YYYYMMDD.{format}）'
    )
    export_parser.add_argument('--drg-data', default=None, help='DRG 数据路径（可选，使用默认路径）')
    export_parser.add_argument('--patient-data', default=None, help='患者事件数据路径（可选，使用默认路径）')
    export_parser.add_argument('--date', help='参考日期 (YYYY-MM-DD)')
    export_parser.add_argument(
        '--threshold',
        type=int,
        default=3,
        help='预警阈值天数'
    )
    export_parser.add_argument(
        '--sort',
        choices=['risk', 'date', 'dept'],
        default='risk',
        help='排序方式'
    )
    export_parser.add_argument(
        '--demo',
        action='store_true',
        help='使用内置示例数据运行（无需准备数据文件）'
    )

    # generate-dashboard 子命令
    dashboard_parser = subparsers.add_parser(
        'generate-dashboard',
        help='生成 HTML 预警仪表盘'
    )
    dashboard_parser.add_argument(
        '--output',
        '-o',
        default=None,
        help='输出 HTML 文件路径（默认: 项目根目录下的 dashboard.html）'
    )
    dashboard_parser.add_argument('--drg-data', default=None, help='DRG 数据路径（可选，使用默认路径）')
    dashboard_parser.add_argument('--patient-data', default=None, help='患者事件数据路径（可选，使用默认路径）')
    dashboard_parser.add_argument('--date', help='参考日期 (YYYY-MM-DD)')
    dashboard_parser.add_argument(
        '--threshold',
        type=int,
        default=3,
        help='预警阈值天数'
    )
    dashboard_parser.add_argument(
        '--demo',
        action='store_true',
        help='使用内置示例数据运行（无需准备数据文件）'
    )

    # report-dept 子命令
    report_parser = subparsers.add_parser(
        'report-dept',
        help='生成科室级超转预警日报'
    )
    report_parser.add_argument(
        '--dept',
        required=True,
        help='科室名称（必需）'
    )
    report_parser.add_argument(
        '--date',
        help='报表日期 (YYYY-MM-DD)，默认使用 --date 参数或当前日期'
    )
    report_parser.add_argument(
        '--format',
        choices=['console', 'markdown'],
        default='console',
        help='输出格式：console=控制台友好，markdown=Markdown格式（默认: console）'
    )
    report_parser.add_argument(
        '--output',
        '-o',
        help='输出文件路径（可选，默认输出到控制台）'
    )
    report_parser.add_argument('--drg-data', default=None, help='DRG 数据路径（可选，使用默认路径）')
    report_parser.add_argument('--patient-data', default=None, help='患者事件数据路径（可选，使用默认路径）')
    report_parser.add_argument(
        '--threshold',
        type=int,
        default=3,
        help='预警阈值天数'
    )
    report_parser.add_argument(
        '--demo',
        action='store_true',
        help='使用内置示例数据运行（无需准备数据文件）'
    )
    report_parser.add_argument(
        '--narrative',
        action='store_true',
        help='生成 LLM 叙述性分析报告'
    )
    report_parser.add_argument(
        '--send',
        action='store_true',
        help='（占位）未来可接入医院 OA/钉钉/飞书通知'
    )

    args = parser.parse_args()

    # 创建 CLI 实例（如果提供了自定义路径则使用，否则使用默认路径）
    # demo 模式优先级最高
    demo_mode = getattr(args, 'demo', False)
    cli = DRGAlertCLI(
        drg_path=args.drg_data if hasattr(args, 'drg_data') and args.drg_data else None,
        patient_path=args.patient_data if hasattr(args, 'patient_data') and args.patient_data else None,
        demo_mode=demo_mode
    )

    if args.command == 'scan-patient':
        result = cli.scan_patient(args.patient_id, args.date, args.threshold, args.narrative)
    elif args.command == 'scan-all':
        result = cli.scan_all(
            args.date,
            args.threshold,
            args.dept,
            args.drg,
            args.sort,
            args.narrative
        )
    elif args.command == 'config':
        if args.show:
            result = cli.get_config()
        elif args.set:
            key, value = args.set
            if key == 'drg-path':
                result = cli.set_config(drg_path=value)
            elif key == 'patient-path':
                result = cli.set_config(patient_path=value)
            else:
                result = {'success': False, 'error': f'未知的配置项: {key}'}
        elif args.drg_path:
            result = cli.set_config(drg_path=args.drg_path)
        elif args.patient_path:
            result = cli.set_config(patient_path=args.patient_path)
        else:
            result = cli.get_config()
    elif args.command == 'export-alerts':
        # 导出预警报告
        from datetime import datetime as dt

        # 获取预警数据
        scan_result = cli.scan_all(
            args.date,
            args.threshold,
            None,  # dept_filter
            None,  # drg_filter
            args.sort,
            False  # include_narrative
        )

        if scan_result.get('error'):
            result = {'success': False, 'error': scan_result['error']}
        else:
            alerts = scan_result.get('alerts', [])
            summary = scan_result.get('summary')

            # 生成默认文件名
            if args.output:
                output_path = args.output
            else:
                output_path = generate_default_filename(args.format)

            # 根据格式导出
            if args.format == 'csv':
                result = export_alerts_to_csv(alerts, output_path)
            elif args.format == 'json':
                result = export_alerts_to_json(alerts, output_path)
            elif args.format == 'markdown':
                # 直接传递字典格式的 summary
                result = export_alerts_to_markdown(alerts, output_path, summary)
    elif args.command == 'generate-dashboard':
        # 生成预警仪表盘
        generator = DashboardGenerator(
            drg_path=args.drg_data,
            patient_path=args.patient_data,
            demo_mode=args.demo
        )
        alerts_data = generator.generate_alerts_data(
            date_str=args.date,
            threshold_days=args.threshold
        )
        html_path = generator.generate_dashboard_html(
            alerts_data=alerts_data,
            output_path=args.output
        )
        result = {
            'success': True,
            'html_path': html_path,
            'alerts_count': len(alerts_data.get('alerts', [])),
            'summary': alerts_data.get('summary', {})
        }
    elif args.command == 'report-dept':
        # 科室日报
        from datetime import datetime as dt

        cli = DRGAlertCLI(
            drg_path=args.drg_data if args.drg_data else None,
            patient_path=args.patient_data if args.patient_data else None,
            demo_mode=args.demo
        )

        # 加载数据
        cli._load_data()
        all_alerts = cli.alert_engine.scan_all_patients(
            cli._patients,
            cli._benchmarks,
            datetime.strptime(args.date, '%Y-%m-%d') if args.date else datetime.now(),
            args.threshold
        )

        # 筛选本科室预警
        dept_name = args.dept
        dept_alerts = [a for a in all_alerts if dept_name.lower() in a.dept_name.lower()]

        if not dept_alerts:
            result = {
                'success': True,
                'message': f'科室 "{dept_name}" 暂无预警患者',
                'dept_name': dept_name,
                'alert_count': 0,
                'report': None
            }
        else:
            # 为每个预警生成整改建议
            for alert in dept_alerts:
                recommendations = cli.rec_generator.generate_recommendations(alert)
                ranked_recs = cli.rec_generator.rank_recommendations(recommendations)
                alert.recommendations = [r.text for r in ranked_recs]

            # 生成 LLM 叙述
            llm_summary = None
            if args.narrative:
                alert_with_narrative = cli.report_generator.generate_batch_with_narrative(dept_alerts)
                llm_summary = alert_with_narrative.get('narrative')

            # 生成日报
            report_date = args.date if args.date else datetime.now().strftime('%Y-%m-%d')
            dept_report = generate_dept_report(
                dept_name=dept_name,
                alerts=dept_alerts,
                all_patients=cli._patients,
                date=report_date,
                llm_summary=llm_summary
            )

            if args.format == 'markdown':
                report_text = dept_report.to_markdown_text()
            else:
                report_text = dept_report.to_console_text()

            if args.output:
                # 输出到文件
                with open(args.output, 'w', encoding='utf-8') as f:
                    f.write(report_text)
                result = {
                    'success': True,
                    'message': f'科室日报已生成',
                    'dept_name': dept_name,
                    'alert_count': len(dept_alerts),
                    'output_path': args.output,
                    'format': args.format
                }
            else:
                # 输出到控制台（返回 report 字段）
                result = {
                    'success': True,
                    'dept_name': dept_name,
                    'alert_count': len(dept_alerts),
                    'report': dept_report.to_dict(),
                    'report_console': report_text if args.format == 'console' else None,
                    'report_markdown': report_text if args.format == 'markdown' else None,
                    'format': args.format
                }

            # --send 占位提示
            if args.send:
                result['send_note'] = '（占位）未来可接入医院 OA/钉钉/飞书通知'
    else:
        parser.print_help()
        sys.exit(1)

    # 输出 JSON 结果
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
