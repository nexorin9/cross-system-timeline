"""
核心对齐引擎 - Core Alignment Engine

将不同来源的事件按患者ID和时间窗口进行匹配对齐，
识别跨系统事件的时序关系。

核心算法：
1. 按患者分组所有事件
2. 对每个患者，按时间排序所有事件
3. 在时间窗口内匹配跨系统对应事件（如 HIS 医嘱 → 计费、护理）
4. 返回匹配对列表和未匹配事件列表
"""

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from src.config import Config, WindowConfig
from src.models.event import Event, EventType


@dataclass
class MatchedPair:
    """
    匹配对 - 表示两个跨系统事件之间的匹配关系

    Attributes:
        primary_event: 主事件（通常是 HIS 医嘱，作为对齐基准）
        matched_event: 匹配事件（计费/护理/检验等）
        time_diff_minutes: 两个事件的时间差（分钟），matched - primary
        system_pair: 系统对元组 (primary_source, matched_source)
    """
    primary_event: Event
    matched_event: Event
    time_diff_minutes: float
    system_pair: Tuple[str, str]

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "primary_event": self.primary_event.to_dict(),
            "matched_event": self.matched_event.to_dict(),
            "time_diff_minutes": self.time_diff_minutes,
            "system_pair": self.system_pair,
        }


@dataclass
class AlignmentResult:
    """
    对齐结果 - 对齐引擎的输出结果

    Attributes:
        matched_pairs: 匹配对列表
        unmatched: 未匹配到对应事件的事件列表
        total_patients: 处理的患者总数
        stats: 统计信息（各系统匹配数、未匹配数等）
    """
    matched_pairs: List[MatchedPair] = field(default_factory=list)
    unmatched: List[Event] = field(default_factory=list)
    total_patients: int = 0
    stats: Dict[str, Dict[str, int]] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "matched_pairs": [pair.to_dict() for pair in self.matched_pairs],
            "unmatched": [e.to_dict() for e in self.unmatched],
            "total_patients": self.total_patients,
            "stats": self.stats,
        }

    def get_pairs_by_type(self, system_pair: Tuple[str, str]) -> List[MatchedPair]:
        """获取指定系统对的匹配对"""
        return [p for p in self.matched_pairs if p.system_pair == system_pair]

    def get_unmatched_by_source(self, source: str) -> List[Event]:
        """获取指定来源的未匹配事件"""
        return [e for e in self.unmatched if e.source_system == source]


class TimeWindowAligner:
    """
    时间窗口对齐器

    根据配置的时间窗口容忍度，将不同系统的事件进行匹配。
    以 HIS 医嘱为主事件，尝试在时间窗口内找到对应的计费、护理、检验事件。

    Attributes:
        config: 配置对象
    """

    def __init__(self, config: Optional[Config] = None):
        """
        初始化对齐器

        Args:
            config: 配置对象，默认使用空配置（使用容忍度默认值）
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
            # 默认为 30 分钟
            return 30

    def _group_by_patient(self, events_by_source: Dict[str, List[Event]]) -> Dict[str, List[Event]]:
        """
        将所有事件按患者ID分组

        Args:
            events_by_source: 按数据源分组的事件字典

        Returns:
            Dict[str, List[Event]], key 为患者ID
        """
        patient_events: Dict[str, List[Event]] = {}

        for source, events in events_by_source.items():
            for event in events:
                patient_id = event.patient_id
                if patient_id not in patient_events:
                    patient_events[patient_id] = []
                patient_events[patient_id].append(event)

        return patient_events

    def _find_matching_events(
        self,
        primary_event: Event,
        candidate_events: List[Event],
        tolerance_minutes: int,
    ) -> List[Tuple[Event, float]]:
        """
        在候选事件列表中查找与主事件匹配的事件

        Args:
            primary_event: 主事件（HIS 医嘱）
            candidate_events: 候选事件列表（按时间排序）
            tolerance_minutes: 时间窗口容忍度（分钟）

        Returns:
            List[Tuple[Event, time_diff_minutes]]，匹配的事件及其时间差
        """
        matches: List[Tuple[Event, float]] = []
        primary_time = primary_event.timestamp

        # 时间窗口范围
        window_start = primary_time - timedelta(minutes=tolerance_minutes)
        window_end = primary_time + timedelta(minutes=tolerance_minutes)

        for candidate in candidate_events:
            # 候选事件必须在时间窗口内
            if window_start <= candidate.timestamp <= window_end:
                time_diff = (candidate.timestamp - primary_time).total_seconds() / 60
                matches.append((candidate, time_diff))

        return matches

    def _align_patient_events(
        self,
        patient_id: str,
        events: List[Event],
        source_systems: List[str],
    ) -> Tuple[List[MatchedPair], List[Event]]:
        """
        对单个患者的事件进行对齐

        Args:
            patient_id: 患者ID
            events: 该患者的所有事件
            source_systems: 数据源系统列表

        Returns:
            (matched_pairs, unmatched_events) 元组
        """
        matched_pairs: List[MatchedPair] = []
        matched_indices: Set[int] = set()

        # 获取 HIS 医嘱事件作为主事件
        his_events = [e for e in events if e.source_system == "his"]
        # 其他系统的事件作为候选
        other_events: Dict[str, List[Event]] = {}
        for source in source_systems:
            if source != "his":
                other_events[source] = [e for e in events if e.source_system == source]
                # 按时间排序
                other_events[source].sort(key=lambda e: e.timestamp)

        # 对每个 HIS 医嘱，查找匹配的计费/护理/检验事件
        for his_idx, his_event in enumerate(his_events):
            for source, candidates in other_events.items():
                if not candidates:
                    continue

                tolerance = self._get_tolerance_minutes(source)
                matches = self._find_matching_events(his_event, candidates, tolerance)

                for matched_event, time_diff in matches:
                    # 找到匹配，创建 MatchedPair
                    pair = MatchedPair(
                        primary_event=his_event,
                        matched_event=matched_event,
                        time_diff_minutes=time_diff,
                        system_pair=("his", source),
                    )
                    matched_pairs.append(pair)

                    # 标记为已匹配（避免重复匹配同一个事件）
                    for cand_idx, cand in enumerate(candidates):
                        if cand.event_id == matched_event.event_id:
                            # 从候选列表中移除已匹配的事件
                            candidates.pop(cand_idx)
                            break

        # 收集未匹配的事件
        unmatched: List[Event] = []
        matched_event_ids: Set[str] = set()
        for pair in matched_pairs:
            matched_event_ids.add(pair.matched_event.event_id)

        for event in events:
            # HIS 事件未匹配也算入（可选，这里主要关注次级系统）
            if event.source_system == "his":
                # 检查是否已经有匹配对以这个 HIS 为主事件
                has_match = any(
                    p.primary_event.event_id == event.event_id
                    for p in matched_pairs
                )
                if not has_match:
                    unmatched.append(event)
            else:
                # 非 HIS 事件如果在匹配对中出现过则跳过
                if event.event_id not in matched_event_ids:
                    unmatched.append(event)

        return matched_pairs, unmatched

    def align(
        self,
        events_by_source: Dict[str, List[Event]],
        config: Optional[Config] = None,
    ) -> AlignmentResult:
        """
        对多源事件进行时间窗口对齐

        Args:
            events_by_source: 按数据源分组的事件字典
                Example: {
                    "his": [Event(...), ...],
                    "billing": [Event(...), ...],
                    "nursing": [Event(...), ...],
                    "lab": [Event(...), ...]
                }
            config: 可选的配置对象

        Returns:
            AlignmentResult 对齐结果

        Example:
            >>> from src.engine import TimeWindowAligner
            >>> from src.config import load_config
            >>> config = load_config()
            >>> aligner = TimeWindowAligner(config)
            >>> result = aligner.align(events_by_source)
            >>> print(f"找到 {len(result.matched_pairs)} 个匹配对")
            >>> print(f"未匹配事件: {len(result.unmatched)}")
        """
        if config:
            self.config = config

        if not events_by_source:
            return AlignmentResult(
                total_patients=0,
                stats={"error": "no events provided"},
            )

        # 获取所有数据源
        source_systems = list(events_by_source.keys())

        # 按患者分组
        patient_events = self._group_by_patient(events_by_source)

        all_matched_pairs: List[MatchedPair] = []
        all_unmatched: List[Event] = []
        stats: Dict[str, Dict[str, int]] = {source: {"matched": 0, "unmatched": 0} for source in source_systems}

        # 对每个患者进行对齐
        for patient_id, events in patient_events.items():
            patient_pairs, patient_unmatched = self._align_patient_events(
                patient_id, events, source_systems
            )
            all_matched_pairs.extend(patient_pairs)
            all_unmatched.extend(patient_unmatched)

        # 统计各系统的匹配情况
        for pair in all_matched_pairs:
            source = pair.matched_event.source_system
            if source in stats:
                stats[source]["matched"] += 1

        # 统计未匹配
        for event in all_unmatched:
            source = event.source_system
            if source in stats:
                stats[source]["unmatched"] += 1

        return AlignmentResult(
            matched_pairs=all_matched_pairs,
            unmatched=all_unmatched,
            total_patients=len(patient_events),
            stats=stats,
        )