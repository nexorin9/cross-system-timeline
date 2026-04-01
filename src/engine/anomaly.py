"""
异常检测模块 - Anomaly Detection Module

对跨系统事件对齐结果进行异常分析，识别三类异常：
1. GAP（缺失）：HIS 医嘱无对应计费/护理/检验记录
2. CONTRADICTION（矛盾）：事件时间顺序不合逻辑（如计费时间早于医嘱时间）
3. DELAY（延迟）：事件时间差超过容忍度阈值

异常严重度计算：
- 根据时间差绝对值计算
- 超过容忍度越多，严重度越高
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from src.config import Config, WindowConfig
from src.engine.aligner import AlignmentResult, MatchedPair


class AnomalyType(Enum):
    """异常类型枚举"""
    GAP = "gap"           # 缺失 - HIS 医嘱无对应记录
    CONTRADICTION = "contradiction"  # 矛盾 - 时间顺序不合逻辑
    DELAY = "delay"        # 延迟 - 时间差超过容忍度


@dataclass
class Anomaly:
    """
    异常记录 - 表示检测到的跨系统事件异常

    Attributes:
        type: 异常类型 (GAP/CONTRADICTION/DELAY)
        patient_id: 患者ID
        event_pair: 关联的事件对元组 (primary_event, matched_event)，GAP 类型时 matched_event 为 None
        time_diff: 时间差（分钟），GAP 类型时为 None
        severity: 严重度 (1-10)，值越大越严重
        description: 异常描述
        system_pair: 系统对元组 (source1, source2)
    """
    type: AnomalyType
    patient_id: str
    event_pair: Tuple[Any, Any]  # (primary_event, matched_event) or (primary_event, None) for GAP
    time_diff: Optional[float]  # 时间差（分钟），GAP 类型时为 None
    severity: int  # 1-10
    description: str
    system_pair: Tuple[str, str]

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        primary, matched = self.event_pair
        return {
            "type": self.type.value,
            "patient_id": self.patient_id,
            "primary_event": primary.to_dict() if primary else None,
            "matched_event": matched.to_dict() if matched else None,
            "time_diff": self.time_diff,
            "severity": self.severity,
            "description": self.description,
            "system_pair": self.system_pair,
        }


class AnomalyDetector:
    """
    异常检测器

    对齐结果进行分析，识别三类异常：
    1. GAP（缺失）：HIS 医嘱在容忍度时间窗口内无对应事件
    2. CONTRADICTION（矛盾）：匹配事件时间早于主事件（负时间差）
    3. DELAY（延迟）：时间差超过容忍度阈值

    Attributes:
        config: 配置对象
    """

    # 严重度阈值（分钟），用于计算严重度等级
    SEVERITY_LEVELS = [
        (30, 1),    # <= 30min: severity 1
        (60, 2),    # 31-60min: severity 2
        (120, 3),   # 61-120min: severity 3
        (240, 4),   # 121-240min: severity 4
        (480, 5),   # 241-480min: severity 5
        (720, 6),   # 481-720min: severity 6
        (1440, 7),  # 721-1440min (1 day): severity 7
        (2880, 8),  # 1441-2880min (2 days): severity 8
        (4320, 9),  # 2881-4320min (3 days): severity 9
        (float('inf'), 10),  # > 3 days: severity 10
    ]

    def __init__(self, config: Optional[Config] = None):
        """
        初始化异常检测器

        Args:
            config: 配置对象，默认使用空配置
        """
        self.config = config or Config()

    def _get_tolerance_minutes(self, source_system: str) -> int:
        """
        获取指定系统的时间窗口容忍度

        Args:
            source_system: 目标系统名称 (billing/nursing/lab)

        Returns:
            容忍度分钟数
        """
        window = self.config.window
        if source_system == "billing":
            return window.billing_tolerance_minutes
        elif source_system == "nursing":
            return window.nursing_tolerance_minutes
        elif source_system == "lab":
            return window.lab_tolerance_minutes
        else:
            return 30

    def _calculate_severity(self, time_diff_minutes: float) -> int:
        """
        根据时间差计算严重度等级

        Args:
            time_diff_minutes: 时间差（分钟），取绝对值

        Returns:
            严重度等级 (1-10)
        """
        abs_diff = abs(time_diff_minutes)
        for threshold, severity in self.SEVERITY_LEVELS:
            if abs_diff <= threshold:
                return severity
        return 10

    def _detect_gap_anomalies(self, alignment_result: AlignmentResult) -> List[Anomaly]:
        """
        检测 GAP（缺失）异常

        HIS 医嘱在容忍度时间窗口内无对应计费/护理/检验事件

        Args:
            alignment_result: 对齐结果

        Returns:
            GAP 异常列表
        """
        anomalies = []

        # 统计已匹配的事件
        matched_his_ids = set()
        for pair in alignment_result.matched_pairs:
            matched_his_ids.add(pair.primary_event.event_id)

        # 找出未匹配的 HIS 事件
        for event in alignment_result.unmatched:
            if event.source_system == "his":
                # 检查是否真的未匹配（不在任何匹配对中作为主事件出现）
                if event.event_id not in matched_his_ids:
                    # 判断是哪个系统缺失了对应记录
                    # 这里简化处理：按医嘱类型推断可能的关联系统
                    anomaly = Anomaly(
                        type=AnomalyType.GAP,
                        patient_id=event.patient_id,
                        event_pair=(event, None),
                        time_diff=None,
                        severity=5,  # GAP 默认中等严重度
                        description=f"医嘱 {event.event_id} 在容忍度时间窗口内无对应记录",
                        system_pair=("his", "unknown"),
                    )
                    anomalies.append(anomaly)

        return anomalies

    def _detect_contradiction_anomalies(self, alignment_result: AlignmentResult) -> List[Anomaly]:
        """
        检测 CONTRADICTION（矛盾）异常

        匹配事件时间早于主事件（负时间差），表示时间顺序不合逻辑

        Args:
            alignment_result: 对齐结果

        Returns:
            CONTRADICTION 异常列表
        """
        anomalies = []

        for pair in alignment_result.matched_pairs:
            if pair.time_diff_minutes < 0:
                # 负时间差表示匹配事件发生在主事件之前（矛盾）
                severity = self._calculate_severity(pair.time_diff_minutes)
                severity = max(severity, 7)  # 矛盾类型最低严重度为 7

                abs_diff = abs(pair.time_diff_minutes)
                description = (
                    f"时间矛盾：{pair.matched_event.source_system} 事件 "
                    f"({pair.matched_event.event_id}) 比 "
                    f"{pair.primary_event.source_system} 事件 "
                    f"({pair.primary_event.event_id}) 早 {abs_diff:.1f} 分钟"
                )

                anomaly = Anomaly(
                    type=AnomalyType.CONTRADICTION,
                    patient_id=pair.primary_event.patient_id,
                    event_pair=(pair.primary_event, pair.matched_event),
                    time_diff=pair.time_diff_minutes,
                    severity=severity,
                    description=description,
                    system_pair=pair.system_pair,
                )
                anomalies.append(anomaly)

        return anomalies

    def _detect_delay_anomalies(self, alignment_result: AlignmentResult) -> List[Anomaly]:
        """
        检测 DELAY（延迟）异常

        时间差超过容忍度阈值

        Args:
            alignment_result: 对齐结果

        Returns:
            DELAY 异常列表
        """
        anomalies = []

        for pair in alignment_result.matched_pairs:
            # 跳过矛盾类型（已在上面检测）
            if pair.time_diff_minutes < 0:
                continue

            tolerance = self._get_tolerance_minutes(pair.matched_event.source_system)
            time_diff = pair.time_diff_minutes

            if time_diff > tolerance:
                # 超过容忍度
                excess = time_diff - tolerance
                severity = self._calculate_severity(excess)

                description = (
                    f"延迟异常：{pair.matched_event.source_system} 事件 "
                    f"({pair.matched_event.event_id}) 相比 "
                    f"{pair.primary_event.source_system} 事件 "
                    f"({pair.primary_event.event_id}) 延迟 {time_diff:.1f} 分钟"
                    f"（容忍度 {tolerance} 分钟，超出 {excess:.1f} 分钟）"
                )

                anomaly = Anomaly(
                    type=AnomalyType.DELAY,
                    patient_id=pair.primary_event.patient_id,
                    event_pair=(pair.primary_event, pair.matched_event),
                    time_diff=time_diff,
                    severity=severity,
                    description=description,
                    system_pair=pair.system_pair,
                )
                anomalies.append(anomaly)

        return anomalies

    def detect(self, alignment_result: AlignmentResult) -> List[Anomaly]:
        """
        检测所有类型的异常

        Args:
            alignment_result: 对齐结果

        Returns:
            异常列表，按严重度降序排列

        Example:
            >>> from src.engine import TimeWindowAligner, AnomalyDetector
            >>> from src.config import load_config
            >>> config = load_config()
            >>> aligner = TimeWindowAligner(config)
            >>> alignment_result = aligner.align(events_by_source)
            >>> detector = AnomalyDetector(config)
            >>> anomalies = detector.detect(alignment_result)
            >>> print(f"检测到 {len(anomalies)} 个异常")
        """
        if not alignment_result:
            return []

        all_anomalies: List[Anomaly] = []

        # 1. 检测 GAP（缺失）异常
        gap_anomalies = self._detect_gap_anomalies(alignment_result)
        all_anomalies.extend(gap_anomalies)

        # 2. 检测 CONTRADICTION（矛盾）异常
        contradiction_anomalies = self._detect_contradiction_anomalies(alignment_result)
        all_anomalies.extend(contradiction_anomalies)

        # 3. 检测 DELAY（延迟）异常
        delay_anomalies = self._detect_delay_anomalies(alignment_result)
        all_anomalies.extend(delay_anomalies)

        # 按严重度降序排列
        all_anomalies.sort(key=lambda a: -a.severity)

        return all_anomalies

    def get_anomaly_stats(self, anomalies: List[Anomaly]) -> Dict[str, Any]:
        """
        获取异常统计信息

        Args:
            anomalies: 异常列表

        Returns:
            统计信息字典
        """
        if not anomalies:
            return {
                "total": 0,
                "by_type": {t.value: 0 for t in AnomalyType},
                "by_severity": {i: 0 for i in range(1, 11)},
                "by_patient": {},
                "avg_severity": 0.0,
            }

        stats = {
            "total": len(anomalies),
            "by_type": {t.value: 0 for t in AnomalyType},
            "by_severity": {i: 0 for i in range(1, 11)},
            "by_patient": {},
            "avg_severity": sum(a.severity for a in anomalies) / len(anomalies),
        }

        for anomaly in anomalies:
            # 按类型统计
            stats["by_type"][anomaly.type.value] += 1

            # 按严重度统计
            stats["by_severity"][anomaly.severity] += 1

            # 按患者统计
            pid = anomaly.patient_id
            if pid not in stats["by_patient"]:
                stats["by_patient"][pid] = 0
            stats["by_patient"][pid] += 1

        return stats
