"""
命令行入口 - CLI Main Entry Point

跨系统事件时间轴对齐分析工具的命令行接口

用法:
    python -m cli.main --data-dir data/
    python -m cli.main --data-dir data/ --format html --output report.html
    python -m cli.main --data-dir data/ --config config.yaml --verbose
"""

import argparse
import csv
import json
import sys
from io import StringIO
from pathlib import Path
from typing import Any, Dict, List, Optional

# 添加项目根目录到 path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.config import add_config_args, load_config
from src.engine import (
    AlignmentResult,
    AnomalyDetector,
    AnomalyType,
    ReportGenerator,
    TimeWindowAligner,
)
from src.loaders import LoaderRegistry


# 默认版本
VERSION = "0.1.0"


def create_parser() -> argparse.ArgumentParser:
    """创建命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="cross-system-timeline",
        description="跨系统事件时间轴对齐 explorer - 读取 HIS 医嘱、计费、护理记录、检验结果等多源数据，"
        "按时间窗口对齐，生成统一时间轴视图，自动标出可疑断点（时间矛盾、数据缺失），输出差异报告。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m cli.main --data-dir data/
  python -m cli.main --data-dir data/ --format html --output report.html
  python -m cli.main --data-dir data/ --config config.yaml --verbose
  python -m cli.main --data-dir data/ --billing-tolerance 45 --verbose
        """,
    )

    # 版本信息
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {VERSION}",
    )

    # 必需参数
    parser.add_argument(
        "--data-dir",
        type=str,
        required=True,
        help="数据目录路径（包含 CSV/JSON 数据文件）",
    )

    # 输出配置
    output_group = parser.add_argument_group("输出配置", "控制分析结果的输出方式")
    output_group.add_argument(
        "--output",
        type=str,
        default=None,
        help="输出文件路径（默认输出到控制台）",
    )
    output_group.add_argument(
        "--format",
        type=str,
        choices=["text", "json", "html", "csv"],
        default="text",
        help="输出格式：text（文本报告）、json（结构化JSON）、html（独立HTML报告）、csv（CSV表格），默认: text",
    )

    # 配置文件
    config_group = parser.add_argument_group("配置文件", "YAML 配置文件路径")
    config_group.add_argument(
        "--config",
        type=str,
        default=None,
        help="YAML 配置文件路径",
    )

    # 详细输出
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="显示详细输出信息",
    )

    # 添加窗口容忍度配置参数
    add_config_args(parser)

    return parser


def load_data(data_dir: str, verbose: bool = False) -> Dict[str, List]:
    """
    加载所有数据源

    Args:
        data_dir: 数据目录路径
        verbose: 是否显示详细输出

    Returns:
        Dict[str, List[Event]] - 按数据源名称分组的事件列表
    """
    if verbose:
        print(f"[INFO] 开始加载数据目录: {data_dir}")

    registry = LoaderRegistry(data_dir)
    events_by_source = registry.load_all()

    if verbose:
        total = sum(len(events) for events in events_by_source.values())
        print(f"[INFO] 数据加载完成，共 {len(events_by_source)} 个数据源，{total} 条事件")
        for source, events in events_by_source.items():
            print(f"       - {source}: {len(events)} 条")

    return events_by_source


def align_events(
    events_by_source: Dict[str, List],
    config,
    verbose: bool = False
) -> AlignmentResult:
    """
    执行事件对齐

    Args:
        events_by_source: 按数据源分组的事件
        config: 配置对象
        verbose: 是否显示详细输出

    Returns:
        AlignmentResult - 对齐结果
    """
    if verbose:
        print("[INFO] 开始事件对齐...")

    aligner = TimeWindowAligner(config)
    alignment_result = aligner.align(events_by_source)

    if verbose:
        print(f"[INFO] 对齐完成")
        print(f"       - 匹配对数: {len(alignment_result.matched_pairs)}")
        print(f"       - 未匹配事件: {len(alignment_result.unmatched)}")
        print(f"       - 患者数: {alignment_result.total_patients}")

    return alignment_result


def detect_anomalies(
    alignment_result: AlignmentResult,
    config,
    verbose: bool = False
) -> List:
    """
    检测异常

    Args:
        alignment_result: 对齐结果
        config: 配置对象
        verbose: 是否显示详细输出

    Returns:
        List[Anomaly] - 异常列表
    """
    if verbose:
        print("[INFO] 开始异常检测...")

    detector = AnomalyDetector(config)
    anomalies = detector.detect(alignment_result)

    if verbose:
        print(f"[INFO] 异常检测完成，共发现 {len(anomalies)} 个异常")

        # 按类型统计
        by_type = {t.value: 0 for t in AnomalyType}
        for a in anomalies:
            by_type[a.type.value] += 1

        for t in AnomalyType:
            count = by_type.get(t.value, 0)
            if count > 0:
                label = {
                    AnomalyType.GAP: "缺失",
                    AnomalyType.CONTRADICTION: "矛盾",
                    AnomalyType.DELAY: "延迟",
                }.get(t, t.value)
                print(f"       - {label} ({t.value}): {count}")

    return anomalies


def output_text(
    anomalies: List,
    alignment_result: AlignmentResult,
    output_path: Optional[str] = None
) -> None:
    """
    输出文本格式报告

    Args:
        anomalies: 异常列表
        alignment_result: 对齐结果
        output_path: 输出文件路径，None 则输出到控制台
    """
    generator = ReportGenerator()

    if output_path:
        report = generator.generate_text_report(anomalies, output_path)
        print(f"[INFO] 文本报告已保存到: {output_path}")
    else:
        # 输出到控制台
        report = generator.generate_text_report(anomalies)
        print(report)


def output_json(
    anomalies: List,
    alignment_result: AlignmentResult,
    output_path: Optional[str] = None
) -> None:
    """
    输出 JSON 格式结果

    Args:
        anomalies: 异常列表
        alignment_result: 对齐结果
        output_path: 输出文件路径，None 则输出到控制台
    """
    generator = ReportGenerator()

    result = {
        "alignment_stats": {
            "total_patients": alignment_result.total_patients,
            "matched_pairs": len(alignment_result.matched_pairs),
            "unmatched_events": len(alignment_result.unmatched),
        },
        "summary": generator.generate_summary(anomalies),
        "anomalies": generator.generate_detail_list(anomalies),
    }

    json_str = json.dumps(result, ensure_ascii=False, indent=2, default=str)

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(json_str)
        print(f"[INFO] JSON 结果已保存到: {output_path}")
    else:
        print(json_str)


def output_html(
    anomalies: List,
    alignment_result: AlignmentResult,
    output_path: str
) -> None:
    """
    输出 HTML 格式报告

    Args:
        anomalies: 异常列表
        alignment_result: 对齐结果
        output_path: 输出文件路径
    """
    generator = ReportGenerator()
    summary = generator.generate_summary(anomalies)
    details = generator.generate_detail_list(anomalies)

    # 生成 HTML 报告
    html_content = _generate_html_report(summary, details)

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"[INFO] HTML 报告已保存到: {output_path}")


def output_csv(
    anomalies: List,
    alignment_result: AlignmentResult,
    output_path: Optional[str] = None
) -> None:
    """
    输出 CSV 格式异常报告

    Args:
        anomalies: 异常列表
        alignment_result: 对齐结果
        output_path: 输出文件路径，None 则输出到控制台
    """
    generator = ReportGenerator()
    details = generator.generate_detail_list(anomalies)

    if not details:
        print("[INFO] 无异常数据，无需导出 CSV")
        return

    # CSV 字段定义
    fieldnames = [
        "type",
        "type_label",
        "patient_id",
        "severity",
        "severity_label",
        "time_diff_minutes",
        "description",
        "system_pair",
        "primary_event_id",
        "primary_event_system",
        "primary_event_time",
        "matched_event_id",
        "matched_event_system",
        "matched_event_time",
    ]

    def flatten_event(event_dict: Optional[Dict]) -> Dict[str, str]:
        """将事件字典展平为CSV字段"""
        if not event_dict:
            return {
                "event_id": "",
                "source_system": "",
                "timestamp": "",
            }
        return {
            "event_id": event_dict.get("event_id", ""),
            "source_system": event_dict.get("source_system", ""),
            "timestamp": event_dict.get("timestamp", ""),
        }

    rows = []
    for d in details:
        primary = d.get("primary_event")
        matched = d.get("matched_event")

        primary_flat = flatten_event(primary)
        matched_flat = flatten_event(matched)

        row = {
            "type": d.get("type", ""),
            "type_label": d.get("type_label", ""),
            "patient_id": d.get("patient_id", ""),
            "severity": d.get("severity", ""),
            "severity_label": d.get("severity_label", ""),
            "time_diff_minutes": d.get("time_diff", ""),
            "description": d.get("description", ""),
            "system_pair": "->".join(d.get("system_pair", [])) if d.get("system_pair") else "",
            "primary_event_id": primary_flat["event_id"],
            "primary_event_system": primary_flat["source_system"],
            "primary_event_time": primary_flat["timestamp"],
            "matched_event_id": matched_flat["event_id"],
            "matched_event_system": matched_flat["source_system"],
            "matched_event_time": matched_flat["timestamp"],
        }
        rows.append(row)

    if output_path:
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        print(f"[INFO] CSV 报告已保存到: {output_path}")
    else:
        # 输出到控制台
        output = StringIO()
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        print(output.getvalue())


def _generate_html_report(summary: Dict[str, Any], details: List[Dict[str, Any]]) -> str:
    """
    生成 HTML 报告内容

    Args:
        summary: 统计摘要
        details: 异常详情列表

    Returns:
        HTML 字符串
    """
    # 按类型分组的统计
    by_type_html = ""
    for t in ["gap", "contradiction", "delay"]:
        count = summary["by_type"].get(t, 0)
        label = {"gap": "缺失", "contradiction": "矛盾", "delay": "延迟"}.get(t, t)
        color = {"gap": "#FF9800", "contradiction": "#F44336", "delay": "#2196F3"}.get(t, "#9E9E9E")
        if count > 0:
            by_type_html += f'<span class="type-badge" style="background:{color}">{label}: {count}</span> '

    # 按严重度分组统计（只显示有数据的）
    severity_html = ""
    for sev in range(1, 11):
        count = summary["by_severity"].get(sev, 0)
        if count > 0:
            severity_html += f'<span class="severity-badge severity-{sev}">严重度{sev}: {count}</span> '

    # 异常详情表格行
    detail_rows = ""
    for d in details:
        # 严重度颜色
        severity_colors = {
            1: "#4CAF50", 2: "#8BC34A", 3: "#CDDC39", 4: "#FFEB3B",
            5: "#FFC107", 6: "#FF9800", 7: "#FF5722", 8: "#F44336",
            9: "#E91E63", 10: "#9C27B0"
        }
        sev_color = severity_colors.get(d["severity"], "#9E9E9E")

        # 类型颜色
        type_colors = {"gap": "#FF9800", "contradiction": "#F44336", "delay": "#2196F3"}
        type_color = type_colors.get(d["type"], "#9E9E9E")

        time_diff = d.get("time_diff_display", "N/A")

        primary_info = ""
        if d.get("primary_event"):
            pe = d["primary_event"]
            primary_info = f"{pe.get('source_system', 'N/A')} - {pe.get('event_id', 'N/A')}"

        matched_info = ""
        if d.get("matched_event"):
            me = d["matched_event"]
            matched_info = f"{me.get('source_system', 'N/A')} - {me.get('event_id', 'N/A')}"

        detail_rows += f"""
        <tr>
            <td><span class="type-badge" style="background:{type_color}">{d['type_label']}</span></td>
            <td>{d['patient_id']}</td>
            <td><span class="severity-badge" style="background:{sev_color}">{d['severity']}级 - {d['severity_label']}</span></td>
            <td>{time_diff}</td>
            <td>{primary_info}</td>
            <td>{matched_info}</td>
            <td>{d['description']}</td>
        </tr>
        """

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>跨系统事件时间轴差异报告</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            padding: 30px;
        }}
        h1 {{
            color: #333;
            border-bottom: 3px solid #2196F3;
            padding-bottom: 15px;
            margin-bottom: 30px;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin-bottom: 30px;
        }}
        .stat-card {{
            background: #fafafa;
            border-radius: 8px;
            padding: 20px;
            border-left: 4px solid #2196F3;
        }}
        .stat-card.highlight {{
            border-left-color: #F44336;
            background: #fff3f3;
        }}
        .stat-value {{
            font-size: 36px;
            font-weight: bold;
            color: #333;
        }}
        .stat-label {{
            color: #666;
            margin-top: 5px;
        }}
        .stat-row {{
            margin-top: 15px;
            padding-top: 15px;
            border-top: 1px solid #eee;
        }}
        .type-badge, .severity-badge {{
            display: inline-block;
            padding: 4px 10px;
            border-radius: 12px;
            color: white;
            font-size: 12px;
            font-weight: 500;
        }}
        .section-title {{
            color: #333;
            margin-top: 30px;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 2px solid #eee;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 15px;
            font-size: 14px;
        }}
        th {{
            background: #fafafa;
            padding: 12px;
            text-align: left;
            border-bottom: 2px solid #ddd;
            font-weight: 600;
        }}
        td {{
            padding: 12px;
            border-bottom: 1px solid #eee;
            vertical-align: top;
        }}
        tr:hover {{
            background: #f9f9f9;
        }}
        .badges {{
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin: 15px 0;
        }}
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #eee;
            color: #999;
            text-align: center;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>跨系统事件时间轴差异报告</h1>

        <div class="stats-grid">
            <div class="stat-card highlight">
                <div class="stat-value">{summary['total']}</div>
                <div class="stat-label">异常总数</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{summary['high_risk_count']}</div>
                <div class="stat-label">高风险异常 (严重度≥7)</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{summary['avg_severity']}</div>
                <div class="stat-label">平均严重度</div>
            </div>
            <div class="stat-card">
                <div class="stat-value">{summary['max_severity']}</div>
                <div class="stat-label">最高严重度</div>
            </div>
        </div>

        <h3 class="section-title">按类型统计</h3>
        <div class="badges">
            {by_type_html or '<span style="color:#999">无异常</span>'}
        </div>

        <h3 class="section-title">按严重度统计</h3>
        <div class="badges">
            {severity_html or '<span style="color:#999">无数据</span>'}
        </div>

        <h3 class="section-title">异常详情列表</h3>
        <table>
            <thead>
                <tr>
                    <th>类型</th>
                    <th>患者ID</th>
                    <th>严重度</th>
                    <th>时间差</th>
                    <th>主事件</th>
                    <th>匹配事件</th>
                    <th>描述</th>
                </tr>
            </thead>
            <tbody>
                {detail_rows or '<tr><td colspan="7" style="text-align:center;color:#999">无异常记录</td></tr>'}
            </tbody>
        </table>

        <div class="footer">
            跨系统事件时间轴对齐 explorer - 生成时间: {summary.get('generated_at', 'N/A')}
        </div>
    </div>
</body>
</html>"""
    return html


def main() -> None:
    """主入口函数"""
    parser = create_parser()
    args = parser.parse_args()

    # 加载配置
    config = load_config(config_path=args.config, args=args)

    # 加载数据
    try:
        events_by_source = load_data(args.data_dir, verbose=args.verbose)
    except FileNotFoundError as e:
        print(f"[ERROR] 数据目录不存在: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"[ERROR] 数据加载失败: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    if not events_by_source:
        print("[WARNING] 未发现任何数据文件", file=sys.stderr)
        sys.exit(1)

    # 对齐事件
    try:
        alignment_result = align_events(events_by_source, config, verbose=args.verbose)
    except Exception as e:
        print(f"[ERROR] 事件对齐失败: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    # 检测异常
    try:
        anomalies = detect_anomalies(alignment_result, config, verbose=args.verbose)
    except Exception as e:
        print(f"[ERROR] 异常检测失败: {e}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    # 输出结果
    output_path = args.output

    if args.format == "text":
        output_text(anomalies, alignment_result, output_path)
    elif args.format == "json":
        output_json(anomalies, alignment_result, output_path)
    elif args.format == "html":
        if not output_path:
            output_path = "report.html"
        output_html(anomalies, alignment_result, output_path)
    elif args.format == "csv":
        if not output_path:
            output_path = "anomalies.csv"
        output_csv(anomalies, alignment_result, output_path)

    if args.verbose:
        print("[INFO] 分析完成")


if __name__ == "__main__":
    main()
