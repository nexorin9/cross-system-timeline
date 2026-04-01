"""
报告生成模块 - Report Generation Module

对检测到的异常生成差异报告，支持：
1. 统计摘要（按类型、患者分组）
2. 详细列表（可导出为 CSV/JSON）
3. 文本报告（可读性好的格式化输出）
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.engine.anomaly import Anomaly, AnomalyType


@dataclass
class ReportConfig:
    """报告配置"""
    title: str = "跨系统事件时间轴差异报告"
    include_metadata: bool = True
    timestamp_format: str = "%Y-%m-%d %H:%M:%S"


class ReportGenerator:
    """
    差异报告生成器

    将异常检测结果转换为可读的统计摘要和详细报告

    Example:
        >>> from src.engine import AnomalyDetector
        >>> from src.engine.report import ReportGenerator
        >>> generator = ReportGenerator()
        >>> summary = generator.generate_summary(anomalies)
        >>> details = generator.generate_detail_list(anomalies)
        >>> generator.generate_text_report(anomalies, "report.txt")
    """

    # 异常类型中文描述（enum keys，用于程序内查找）
    TYPE_LABELS = {
        AnomalyType.GAP: "缺失",
        AnomalyType.CONTRADICTION: "矛盾",
        AnomalyType.DELAY: "延迟",
    }

    # 异常类型中文描述（string keys，用于JSON序列化）
    TYPE_LABELS_STR = {
        "gap": "缺失",
        "contradiction": "矛盾",
        "delay": "延迟",
    }

    # 严重度等级描述
    SEVERITY_LABELS = {
        1: "极低",
        2: "很低",
        3: "低",
        4: "较低",
        5: "中等",
        6: "较高",
        7: "高",
        8: "很高",
        9: "极高",
        10: "极严重",
    }

    def __init__(self, config: Optional[ReportConfig] = None):
        """
        初始化报告生成器

        Args:
            config: 报告配置，默认使用默认配置
        """
        self.config = config or ReportConfig()

    def generate_summary(self, anomalies: List[Anomaly]) -> Dict[str, Any]:
        """
        生成统计摘要

        Args:
            anomalies: 异常列表

        Returns:
            统计摘要字典，包含：
            - total: 异常总数
            - by_type: 按类型统计 {"gap": N, "contradiction": N, "delay": N}
            - by_severity: 按严重度统计 {1: N, 2: N, ...}
            - by_patient: 按患者分组统计 {patient_id: count}
            - avg_severity: 平均严重度
            - max_severity: 最高严重度
            - high_risk_count: 高风险（严重度>=7）异常数
            - type_labels: 类型中文描述映射
            - severity_labels: 严重度中文描述映射
        """
        if not anomalies:
            return {
                "total": 0,
                "by_type": {t.value: 0 for t in AnomalyType},
                "by_severity": {i: 0 for i in range(1, 11)},
                "by_patient": {},
                "avg_severity": 0.0,
                "max_severity": 0,
                "high_risk_count": 0,
                "type_labels": self.TYPE_LABELS_STR,
                "severity_labels": self.SEVERITY_LABELS,
            }

        # 按类型统计
        by_type = {t.value: 0 for t in AnomalyType}
        for a in anomalies:
            by_type[a.type.value] += 1

        # 按严重度统计
        by_severity = {i: 0 for i in range(1, 11)}
        for a in anomalies:
            by_severity[a.severity] += 1

        # 按患者分组
        by_patient: Dict[str, int] = {}
        for a in anomalies:
            by_patient[a.patient_id] = by_patient.get(a.patient_id, 0) + 1

        # 计算统计值
        total = len(anomalies)
        avg_severity = sum(a.severity for a in anomalies) / total
        max_severity = max(a.severity for a in anomalies)
        high_risk_count = sum(1 for a in anomalies if a.severity >= 7)

        return {
            "total": total,
            "by_type": by_type,
            "by_severity": by_severity,
            "by_patient": by_patient,
            "avg_severity": round(avg_severity, 2),
            "max_severity": max_severity,
            "high_risk_count": high_risk_count,
            "type_labels": self.TYPE_LABELS_STR,
            "severity_labels": self.SEVERITY_LABELS,
        }

    def generate_detail_list(self, anomalies: List[Anomaly]) -> List[Dict[str, Any]]:
        """
        生成详细异常列表

        Args:
            anomalies: 异常列表

        Returns:
            异常详情列表，每个元素包含：
            - type: 异常类型
            - type_label: 类型中文描述
            - patient_id: 患者ID
            - severity: 严重度等级
            - severity_label: 严重度中文描述
            - time_diff: 时间差（分钟），GAP类型为None
            - description: 异常描述
            - system_pair: 系统对
            - primary_event: 主事件信息（dict或None）
            - matched_event: 匹配事件信息（dict或None）
        """
        details = []
        for a in anomalies:
            primary, matched = a.event_pair

            detail = {
                "type": a.type.value,
                "type_label": self.TYPE_LABELS.get(a.type, a.type.value),
                "patient_id": a.patient_id,
                "severity": a.severity,
                "severity_label": self.SEVERITY_LABELS.get(a.severity, str(a.severity)),
                "time_diff": a.time_diff,
                "time_diff_display": f"{a.time_diff:.1f}分钟" if a.time_diff is not None else "N/A",
                "description": a.description,
                "system_pair": a.system_pair,
                "primary_event": primary.to_dict() if primary else None,
                "matched_event": matched.to_dict() if matched else None,
            }
            details.append(detail)

        return details

    def generate_text_report(
        self,
        anomalies: List[Anomaly],
        output_path: Optional[str] = None,
    ) -> str:
        """
        生成文本格式报告

        Args:
            anomalies: 异常列表
            output_path: 输出文件路径，若为 None 则只返回字符串

        Returns:
            报告文本内容
        """
        lines = []
        now = datetime.now().strftime(self.config.timestamp_format)

        # 报告头
        lines.append("=" * 70)
        lines.append(f"{self.config.title}")
        lines.append("=" * 70)
        lines.append(f"生成时间: {now}")
        lines.append("")

        # 统计摘要
        summary = self.generate_summary(anomalies)
        lines.append("【统计摘要】")
        lines.append("-" * 40)
        lines.append(f"  异常总数: {summary['total']}")
        lines.append(f"  高风险异常 (严重度≥7): {summary['high_risk_count']}")
        lines.append(f"  平均严重度: {summary['avg_severity']}")
        lines.append(f"  最高严重度: {summary['max_severity']} ({self.SEVERITY_LABELS.get(summary['max_severity'], '')})")
        lines.append("")

        # 按类型统计
        lines.append("  按类型统计:")
        for t in AnomalyType:
            count = summary['by_type'].get(t.value, 0)
            label = self.TYPE_LABELS.get(t, t.value)
            lines.append(f"    - {label} ({t.value}): {count}")
        lines.append("")

        # 按严重度统计
        lines.append("  按严重度统计:")
        non_zero_severities = [(i, summary['by_severity'][i]) for i in range(1, 11) if summary['by_severity'][i] > 0]
        for sev, count in non_zero_severities:
            label = self.SEVERITY_LABELS.get(sev, str(sev))
            lines.append(f"    - {sev}级 ({label}): {count}")
        lines.append("")

        # 按患者分组
        lines.append("  按患者统计 (Top 10):")
        patient_items = sorted(summary['by_patient'].items(), key=lambda x: -x[1])
        for pid, count in patient_items[:10]:
            lines.append(f"    - {pid}: {count}")
        if len(patient_items) > 10:
            lines.append(f"    - ... 还有 {len(patient_items) - 10} 位患者")
        lines.append("")

        # 详细列表
        if anomalies:
            lines.append("【异常详情】")
            lines.append("-" * 40)

            for i, a in enumerate(anomalies, 1):
                primary, matched = a.event_pair

                lines.append(f"\n  [{i}] {self.TYPE_LABELS.get(a.type, a.type.value)}异常")
                lines.append(f"      患者: {a.patient_id}")
                lines.append(f"      严重度: {a.severity} ({self.SEVERITY_LABELS.get(a.severity, '')})")
                lines.append(f"      系统对: {' -> '.join(a.system_pair)}")

                if a.time_diff is not None:
                    lines.append(f"      时间差: {a.time_diff:.1f} 分钟")

                lines.append(f"      描述: {a.description}")

                # 主事件详情
                if primary:
                    lines.append(f"      主事件:")
                    lines.append(f"        - ID: {primary.event_id}")
                    lines.append(f"        - 系统: {primary.source_system}")
                    lines.append(f"        - 时间: {primary.timestamp.strftime('%Y-%m-%d %H:%M:%S') if primary.timestamp else 'N/A'}")

                # 匹配事件详情
                if matched:
                    lines.append(f"      匹配事件:")
                    lines.append(f"        - ID: {matched.event_id}")
                    lines.append(f"        - 系统: {matched.source_system}")
                    lines.append(f"        - 时间: {matched.timestamp.strftime('%Y-%m-%d %H:%M:%S') if matched.timestamp else 'N/A'}")

                lines.append("")

        # 页脚
        lines.append("=" * 70)
        lines.append("报告结束")
        lines.append("=" * 70)

        report_text = "\n".join(lines)

        # 写入文件
        if output_path:
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(report_text)

        return report_text
