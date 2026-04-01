"""
异常检测模块单元测试 - Anomaly Detection Module Unit Tests
"""

import pytest
from datetime import datetime, timedelta

from src.config import Config, WindowConfig
from src.engine.aligner import AlignmentResult, MatchedPair
from src.engine.anomaly import (
    Anomaly,
    AnomalyDetector,
    AnomalyType,
)
from src.models.event import Event, EventType


def create_event(
    event_id: str,
    patient_id: str,
    source_system: str,
    event_type: EventType,
    timestamp: datetime,
    **kwargs
) -> Event:
    """创建测试用事件的辅助函数"""
    return Event(
        event_id=event_id,
        patient_id=patient_id,
        source_system=source_system,
        event_type=event_type,
        timestamp=timestamp,
        metadata=kwargs,
    )


class TestAnomalyType:
    """AnomalyType 枚举测试"""

    def test_anomaly_type_values(self):
        """测试异常类型枚举值"""
        assert AnomalyType.GAP.value == "gap"
        assert AnomalyType.CONTRADICTION.value == "contradiction"
        assert AnomalyType.DELAY.value == "delay"

    def test_anomaly_type_count(self):
        """测试异常类型数量"""
        assert len(AnomalyType) == 3


class TestAnomaly:
    """Anomaly 数据类测试"""

    def test_anomaly_creation(self):
        """测试异常记录创建"""
        primary = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 9, 30, 0)
        )

        anomaly = Anomaly(
            type=AnomalyType.DELAY,
            patient_id="P001",
            event_pair=(primary, matched),
            time_diff=30.0,
            severity=5,
            description="测试异常",
            system_pair=("his", "billing"),
        )

        assert anomaly.type == AnomalyType.DELAY
        assert anomaly.patient_id == "P001"
        assert anomaly.time_diff == 30.0
        assert anomaly.severity == 5
        assert anomaly.system_pair == ("his", "billing")

    def test_anomaly_to_dict(self):
        """测试异常记录序列化"""
        primary = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 9, 30, 0)
        )

        anomaly = Anomaly(
            type=AnomalyType.DELAY,
            patient_id="P001",
            event_pair=(primary, matched),
            time_diff=30.0,
            severity=5,
            description="测试异常",
            system_pair=("his", "billing"),
        )

        d = anomaly.to_dict()
        assert d["type"] == "delay"
        assert d["patient_id"] == "P001"
        assert d["time_diff"] == 30.0
        assert d["severity"] == 5
        assert d["system_pair"] == ("his", "billing")
        assert d["primary_event"]["event_id"] == "E1"
        assert d["matched_event"]["event_id"] == "B1"

    def test_anomaly_gap_without_matched_event(self):
        """测试 GAP 异常（无匹配事件）"""
        primary = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )

        anomaly = Anomaly(
            type=AnomalyType.GAP,
            patient_id="P001",
            event_pair=(primary, None),
            time_diff=None,
            severity=5,
            description="医嘱无对应记录",
            system_pair=("his", "unknown"),
        )

        assert anomaly.type == AnomalyType.GAP
        assert anomaly.event_pair[1] is None
        assert anomaly.time_diff is None


class TestAnomalyDetector:
    """AnomalyDetector 类测试"""

    def test_detector_init(self):
        """测试检测器初始化"""
        detector = AnomalyDetector()
        assert detector.config is not None

        config = Config()
        detector = AnomalyDetector(config)
        assert detector.config == config

    def test_calculate_severity_low(self):
        """测试严重度计算 - 低延迟"""
        detector = AnomalyDetector()
        assert detector._calculate_severity(15) == 1
        assert detector._calculate_severity(30) == 1
        assert detector._calculate_severity(45) == 2

    def test_calculate_severity_medium(self):
        """测试严重度计算 - 中延迟"""
        detector = AnomalyDetector()
        assert detector._calculate_severity(90) == 3
        assert detector._calculate_severity(180) == 4
        assert detector._calculate_severity(360) == 5

    def test_calculate_severity_high(self):
        """测试严重度计算 - 高延迟"""
        detector = AnomalyDetector()
        assert detector._calculate_severity(600) == 6
        assert detector._calculate_severity(1000) == 7
        assert detector._calculate_severity(3000) == 9

    def test_calculate_severity_very_high(self):
        """测试严重度计算 - 极高延迟"""
        detector = AnomalyDetector()
        assert detector._calculate_severity(5000) == 10

    def test_get_tolerance_minutes(self):
        """测试容忍度获取"""
        config = Config(window=WindowConfig(
            billing_tolerance_minutes=30,
            nursing_tolerance_minutes=60,
            lab_tolerance_minutes=240,
        ))
        detector = AnomalyDetector(config)

        assert detector._get_tolerance_minutes("billing") == 30
        assert detector._get_tolerance_minutes("nursing") == 60
        assert detector._get_tolerance_minutes("lab") == 240
        assert detector._get_tolerance_minutes("unknown") == 30  # 默认值


class TestDetectContradictions:
    """矛盾检测测试"""

    def test_detect_contradiction_positive_time_diff(self):
        """测试无矛盾情况（正时间差）"""
        primary = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 9, 30, 0)  # 30分钟后
        )

        pair = MatchedPair(
            primary_event=primary,
            matched_event=matched,
            time_diff_minutes=30.0,
            system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair],
            unmatched=[],
            total_patients=1,
            stats={"his": {"matched": 1, "unmatched": 0}, "billing": {"matched": 1, "unmatched": 0}},
        )

        detector = AnomalyDetector()
        anomalies = detector.detect(result)

        contradiction_anomalies = [a for a in anomalies if a.type == AnomalyType.CONTRADICTION]
        assert len(contradiction_anomalies) == 0

    def test_detect_contradiction_negative_time_diff(self):
        """测试检测矛盾（负时间差）"""
        primary = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 8, 30, 0)  # 30分钟前
        )

        pair = MatchedPair(
            primary_event=primary,
            matched_event=matched,
            time_diff_minutes=-30.0,
            system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair],
            unmatched=[],
            total_patients=1,
            stats={"his": {"matched": 1, "unmatched": 0}, "billing": {"matched": 1, "unmatched": 0}},
        )

        detector = AnomalyDetector()
        anomalies = detector.detect(result)

        contradiction_anomalies = [a for a in anomalies if a.type == AnomalyType.CONTRADICTION]
        assert len(contradiction_anomalies) == 1
        assert contradiction_anomalies[0].severity >= 7  # 矛盾类型最低严重度为 7

    def test_detect_multiple_contradictions(self):
        """测试检测多个矛盾"""
        primary1 = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched1 = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 8, 0, 0)  # 60分钟前
        )

        primary2 = create_event(
            "E2", "P002", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 10, 0, 0)
        )
        matched2 = create_event(
            "N1", "P002", "nursing", EventType.NURSING,
            datetime(2026, 4, 1, 9, 0, 0)  # 60分钟前
        )

        pair1 = MatchedPair(
            primary_event=primary1, matched_event=matched1,
            time_diff_minutes=-60.0, system_pair=("his", "billing"),
        )
        pair2 = MatchedPair(
            primary_event=primary2, matched_event=matched2,
            time_diff_minutes=-60.0, system_pair=("his", "nursing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair1, pair2],
            unmatched=[],
            total_patients=2,
            stats={},
        )

        detector = AnomalyDetector()
        anomalies = detector.detect(result)

        contradiction_anomalies = [a for a in anomalies if a.type == AnomalyType.CONTRADICTION]
        assert len(contradiction_anomalies) == 2


class TestDetectDelays:
    """延迟检测测试"""

    def test_detect_delay_within_tolerance(self):
        """测试容忍度内延迟（无异常）"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))
        primary = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 9, 20, 0)  # 20分钟后，在容忍度内
        )

        pair = MatchedPair(
            primary_event=primary,
            matched_event=matched,
            time_diff_minutes=20.0,
            system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair],
            unmatched=[],
            total_patients=1,
            stats={"billing": {"matched": 1, "unmatched": 0}},
        )

        detector = AnomalyDetector(config)
        anomalies = detector.detect(result)

        delay_anomalies = [a for a in anomalies if a.type == AnomalyType.DELAY]
        assert len(delay_anomalies) == 0

    def test_detect_delay_exceeds_tolerance(self):
        """测试超过容忍度的延迟"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))
        primary = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 10, 0, 0)  # 60分钟后，超过容忍度
        )

        pair = MatchedPair(
            primary_event=primary,
            matched_event=matched,
            time_diff_minutes=60.0,
            system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair],
            unmatched=[],
            total_patients=1,
            stats={"billing": {"matched": 1, "unmatched": 0}},
        )

        detector = AnomalyDetector(config)
        anomalies = detector.detect(result)

        delay_anomalies = [a for a in anomalies if a.type == AnomalyType.DELAY]
        assert len(delay_anomalies) == 1
        assert delay_anomalies[0].severity >= 1

    def test_detect_multiple_delays(self):
        """测试检测多个延迟"""
        config = Config(window=WindowConfig(
            billing_tolerance_minutes=30,
            nursing_tolerance_minutes=60,
        ))

        # 超出 billing 容忍度
        primary1 = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched1 = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 10, 0, 0)  # 60分钟后
        )

        # 超出 nursing 容忍度
        primary2 = create_event(
            "E2", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched2 = create_event(
            "N1", "P001", "nursing", EventType.NURSING,
            datetime(2026, 4, 1, 11, 0, 0)  # 120分钟后
        )

        pair1 = MatchedPair(
            primary_event=primary1, matched_event=matched1,
            time_diff_minutes=60.0, system_pair=("his", "billing"),
        )
        pair2 = MatchedPair(
            primary_event=primary2, matched_event=matched2,
            time_diff_minutes=120.0, system_pair=("his", "nursing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair1, pair2],
            unmatched=[],
            total_patients=1,
            stats={},
        )

        detector = AnomalyDetector(config)
        anomalies = detector.detect(result)

        delay_anomalies = [a for a in anomalies if a.type == AnomalyType.DELAY]
        assert len(delay_anomalies) == 2


class TestDetectGaps:
    """缺失检测测试"""

    def test_detect_gap_unmatched_his_event(self):
        """测试检测 GAP（未匹配的 HIS 事件）"""
        # 创建一个未匹配的 HIS 事件
        unmatched_his = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )

        # 创建一个已匹配的 HIS 事件（不应被报告为 GAP）
        matched_his = create_event(
            "E2", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 10, 0, 0)
        )
        matched_billing = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 10, 15, 0)
        )

        pair = MatchedPair(
            primary_event=matched_his,
            matched_event=matched_billing,
            time_diff_minutes=15.0,
            system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair],
            unmatched=[unmatched_his],  # E1 未匹配
            total_patients=1,
            stats={"his": {"matched": 1, "unmatched": 1}},
        )

        detector = AnomalyDetector()
        anomalies = detector.detect(result)

        gap_anomalies = [a for a in anomalies if a.type == AnomalyType.GAP]
        assert len(gap_anomalies) == 1
        assert gap_anomalies[0].patient_id == "P001"


class TestMixedAnomalies:
    """混合异常测试"""

    def test_detect_mixed_anomalies(self):
        """测试检测多种类型异常"""
        config = Config(window=WindowConfig(
            billing_tolerance_minutes=30,
            nursing_tolerance_minutes=60,
        ))

        # 1. 矛盾事件
        primary1 = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched1 = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 8, 0, 0)  # 负时间差
        )
        pair1 = MatchedPair(
            primary_event=primary1, matched_event=matched1,
            time_diff_minutes=-60.0, system_pair=("his", "billing"),
        )

        # 2. 延迟事件
        primary2 = create_event(
            "E2", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched2 = create_event(
            "N1", "P001", "nursing", EventType.NURSING,
            datetime(2026, 4, 1, 11, 0, 0)  # 超过容忍度
        )
        pair2 = MatchedPair(
            primary_event=primary2, matched_event=matched2,
            time_diff_minutes=120.0, system_pair=("his", "nursing"),
        )

        # 3. 未匹配 HIS 事件（GAP）
        unmatched_his = create_event(
            "E3", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 12, 0, 0)
        )

        result = AlignmentResult(
            matched_pairs=[pair1, pair2],
            unmatched=[unmatched_his],
            total_patients=1,
            stats={},
        )

        detector = AnomalyDetector(config)
        anomalies = detector.detect(result)

        assert len(anomalies) == 3
        assert any(a.type == AnomalyType.CONTRADICTION for a in anomalies)
        assert any(a.type == AnomalyType.DELAY for a in anomalies)
        assert any(a.type == AnomalyType.GAP for a in anomalies)

    def test_anomalies_sorted_by_severity(self):
        """测试异常按严重度降序排列"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))

        # 创建不同严重度的异常
        primary1 = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched1 = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 8, 0, 0)  # 矛盾，严重度高
        )
        pair1 = MatchedPair(
            primary_event=primary1, matched_event=matched1,
            time_diff_minutes=-60.0, system_pair=("his", "billing"),
        )

        primary2 = create_event(
            "E2", "P002", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched2 = create_event(
            "B2", "P002", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 9, 45, 0)  # 延迟，轻微
        )
        pair2 = MatchedPair(
            primary_event=primary2, matched_event=matched2,
            time_diff_minutes=45.0, system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair1, pair2],
            unmatched=[],
            total_patients=2,
            stats={},
        )

        detector = AnomalyDetector(config)
        anomalies = detector.detect(result)

        # 严重度应该降序排列
        for i in range(len(anomalies) - 1):
            assert anomalies[i].severity >= anomalies[i + 1].severity


class TestAnomalyStats:
    """异常统计测试"""

    def test_get_anomaly_stats_empty(self):
        """测试空异常列表统计"""
        detector = AnomalyDetector()
        stats = detector.get_anomaly_stats([])

        assert stats["total"] == 0
        assert stats["by_type"]["gap"] == 0
        assert stats["by_type"]["contradiction"] == 0
        assert stats["by_type"]["delay"] == 0
        assert stats["avg_severity"] == 0.0

    def test_get_anomaly_stats(self):
        """测试异常列表统计"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))

        primary1 = create_event(
            "E1", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0)
        )
        matched1 = create_event(
            "B1", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 8, 0, 0)
        )
        pair1 = MatchedPair(
            primary_event=primary1, matched_event=matched1,
            time_diff_minutes=-60.0, system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair1],
            unmatched=[],
            total_patients=1,
            stats={},
        )

        detector = AnomalyDetector(config)
        anomalies = detector.detect(result)
        stats = detector.get_anomaly_stats(anomalies)

        assert stats["total"] == 1
        assert stats["by_type"]["contradiction"] == 1
        assert "P001" in stats["by_patient"]


class TestEmptyAlignmentResult:
    """空对齐结果测试"""

    def test_detect_empty_result(self):
        """测试空对齐结果的异常检测"""
        result = AlignmentResult(
            matched_pairs=[],
            unmatched=[],
            total_patients=0,
            stats={},
        )

        detector = AnomalyDetector()
        anomalies = detector.detect(result)

        assert len(anomalies) == 0


class TestRealDataScenarios:
    """真实数据场景测试"""

    def test_his_billing_contradiction_time_ahead(self):
        """场景：计费时间早于医嘱执行时间（时间矛盾）"""
        # HIS 医嘱：2026-04-01 09:00:00 开嘱
        his_order = create_event(
            "ORD001", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0),
            order_type="检查", item_name="胃镜"
        )

        # 计费记录：2026-04-01 08:30:00 计费（早于开嘱）
        billing = create_event(
            "BILL001", "P001", "billing", EventType.BILLING,
            datetime(2026, 4, 1, 8, 30, 0),
            item_name="胃镜检查"
        )

        pair = MatchedPair(
            primary_event=his_order,
            matched_event=billing,
            time_diff_minutes=-30.0,
            system_pair=("his", "billing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair],
            unmatched=[],
            total_patients=1,
            stats={},
        )

        detector = AnomalyDetector()
        anomalies = detector.detect(result)

        assert len(anomalies) == 1
        assert anomalies[0].type == AnomalyType.CONTRADICTION
        assert anomalies[0].severity == 7  # 矛盾类型最低严重度

    def test_nursing_delay_beyond_tolerance(self):
        """场景：护理记录延迟超过容忍度"""
        config = Config(window=WindowConfig(nursing_tolerance_minutes=60))

        # HIS 医嘱：2026-04-01 09:00:00 开嘱
        his_order = create_event(
            "ORD001", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0),
            order_type="护理", item_name="术后护理"
        )

        # 护理记录：2026-04-01 11:30:00（90分钟后，超过60分钟容忍度）
        nursing = create_event(
            "NUR001", "P001", "nursing", EventType.NURSING,
            datetime(2026, 4, 1, 11, 30, 0),
            record_type="vital_signs"
        )

        pair = MatchedPair(
            primary_event=his_order,
            matched_event=nursing,
            time_diff_minutes=150.0,
            system_pair=("his", "nursing"),
        )

        result = AlignmentResult(
            matched_pairs=[pair],
            unmatched=[],
            total_patients=1,
            stats={},
        )

        detector = AnomalyDetector(config)
        anomalies = detector.detect(result)

        delay_anomalies = [a for a in anomalies if a.type == AnomalyType.DELAY]
        assert len(delay_anomalies) == 1
        assert delay_anomalies[0].severity >= 3  # 超过容忍度 90 分钟

    def test_lab_gap_no_matching_record(self):
        """场景：检验医嘱无对应 LIS 结果记录"""
        # HIS 医嘱
        his_order = create_event(
            "ORD001", "P001", "his", EventType.HIS_ORDER,
            datetime(2026, 4, 1, 9, 0, 0),
            order_type="检验", item_name="生化全套"
        )

        # 无对应的 lab 结果（GAP）
        result = AlignmentResult(
            matched_pairs=[],
            unmatched=[his_order],
            total_patients=1,
            stats={},
        )

        detector = AnomalyDetector()
        anomalies = detector.detect(result)

        gap_anomalies = [a for a in anomalies if a.type == AnomalyType.GAP]
        assert len(gap_anomalies) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
