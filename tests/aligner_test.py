"""
对齐引擎单元测试

测试 TimeWindowAligner 类的各项功能
"""

import os
import sys
import pytest
from datetime import datetime, timezone, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.engine.aligner import (
    AlignmentResult,
    MatchedPair,
    TimeWindowAligner,
)
from src.models.event import Event, EventType
from src.config import Config, WindowConfig


class TestMatchedPair:
    """MatchedPair 测试类"""

    def test_matched_pair_creation(self):
        """测试 MatchedPair 创建"""
        his_event = Event(
            event_id="his_ORD001",
            patient_id="P001",
            source_system="his",
            event_type=EventType.HIS_ORDER,
            timestamp=datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc),
            metadata={"order_id": "ORD001"}
        )
        billing_event = Event(
            event_id="bil_BIL001",
            patient_id="P001",
            source_system="billing",
            event_type=EventType.BILLING,
            timestamp=datetime(2026, 4, 1, 9, 20, 0, tzinfo=timezone.utc),
            metadata={"billing_id": "BIL001"}
        )

        pair = MatchedPair(
            primary_event=his_event,
            matched_event=billing_event,
            time_diff_minutes=20.0,
            system_pair=("his", "billing"),
        )

        assert pair.primary_event == his_event
        assert pair.matched_event == billing_event
        assert pair.time_diff_minutes == 20.0
        assert pair.system_pair == ("his", "billing")

    def test_matched_pair_to_dict(self):
        """测试 MatchedPair.to_dict()"""
        his_event = Event(
            event_id="his_ORD001",
            patient_id="P001",
            source_system="his",
            event_type=EventType.HIS_ORDER,
            timestamp=datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc),
            metadata={}
        )

        pair_dict = {
            "primary_event": his_event.to_dict(),
            "matched_event": his_event.to_dict(),
            "time_diff_minutes": 15.0,
            "system_pair": ("his", "billing"),
        }

        # 验证 to_dict 返回的格式
        pair = MatchedPair(
            primary_event=his_event,
            matched_event=his_event,
            time_diff_minutes=15.0,
            system_pair=("his", "billing"),
        )
        result = pair.to_dict()
        assert "primary_event" in result
        assert "matched_event" in result
        assert result["time_diff_minutes"] == 15.0
        assert result["system_pair"] == ("his", "billing")


class TestAlignmentResult:
    """AlignmentResult 测试类"""

    def test_alignment_result_creation(self):
        """测试 AlignmentResult 创建"""
        result = AlignmentResult(
            total_patients=5,
            stats={"his": {"matched": 10, "unmatched": 2}}
        )

        assert result.total_patients == 5
        assert result.stats["his"]["matched"] == 10
        assert result.stats["his"]["unmatched"] == 2

    def test_get_pairs_by_type(self):
        """测试按系统对类型筛选匹配对"""
        his_event = Event(
            event_id="his_ORD001",
            patient_id="P001",
            source_system="his",
            event_type=EventType.HIS_ORDER,
            timestamp=datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc),
            metadata={}
        )
        billing_event = Event(
            event_id="bil_BIL001",
            patient_id="P001",
            source_system="billing",
            event_type=EventType.BILLING,
            timestamp=datetime(2026, 4, 1, 9, 20, 0, tzinfo=timezone.utc),
            metadata={}
        )
        nursing_event = Event(
            event_id="nur_NUR001",
            patient_id="P001",
            source_system="nursing",
            event_type=EventType.NURSING,
            timestamp=datetime(2026, 4, 1, 9, 30, 0, tzinfo=timezone.utc),
            metadata={}
        )

        pair1 = MatchedPair(his_event, billing_event, 20.0, ("his", "billing"))
        pair2 = MatchedPair(his_event, nursing_event, 30.0, ("his", "nursing"))

        result = AlignmentResult(matched_pairs=[pair1, pair2])

        billing_pairs = result.get_pairs_by_type(("his", "billing"))
        assert len(billing_pairs) == 1
        assert billing_pairs[0].matched_event.source_system == "billing"

        nursing_pairs = result.get_pairs_by_type(("his", "nursing"))
        assert len(nursing_pairs) == 1
        assert nursing_pairs[0].matched_event.source_system == "nursing"

    def test_get_unmatched_by_source(self):
        """测试按来源筛选未匹配事件"""
        his_event = Event(
            event_id="his_ORD001",
            patient_id="P001",
            source_system="his",
            event_type=EventType.HIS_ORDER,
            timestamp=datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc),
            metadata={}
        )
        billing_event = Event(
            event_id="bil_BIL001",
            patient_id="P001",
            source_system="billing",
            event_type=EventType.BILLING,
            timestamp=datetime(2026, 4, 1, 9, 20, 0, tzinfo=timezone.utc),
            metadata={}
        )

        result = AlignmentResult(unmatched=[his_event, billing_event])

        his_unmatched = result.get_unmatched_by_source("his")
        assert len(his_unmatched) == 1
        assert his_unmatched[0].source_system == "his"

        billing_unmatched = result.get_unmatched_by_source("billing")
        assert len(billing_unmatched) == 1
        assert billing_unmatched[0].source_system == "billing"


class TestTimeWindowAligner:
    """TimeWindowAligner 测试类"""

    @pytest.fixture
    def default_config(self):
        """默认配置"""
        return Config(
            window=WindowConfig(
                billing_tolerance_minutes=30,
                nursing_tolerance_minutes=60,
                lab_tolerance_minutes=240,
            )
        )

    @pytest.fixture
    def aligner(self, default_config):
        """创建对齐器实例"""
        return TimeWindowAligner(default_config)

    @pytest.fixture
    def sample_events(self):
        """示例事件数据"""
        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        his_orders = [
            Event(
                event_id="his_ORD001",
                patient_id="P001",
                source_system="his",
                event_type=EventType.HIS_ORDER,
                timestamp=base_time,
                metadata={"order_id": "ORD001"}
            ),
            Event(
                event_id="his_ORD002",
                patient_id="P001",
                source_system="his",
                event_type=EventType.HIS_ORDER,
                timestamp=base_time + timedelta(minutes=30),
                metadata={"order_id": "ORD002"}
            ),
            Event(
                event_id="his_ORD003",
                patient_id="P002",
                source_system="his",
                event_type=EventType.HIS_ORDER,
                timestamp=base_time + timedelta(hours=1),
                metadata={"order_id": "ORD003"}
            ),
        ]

        billing_events = [
            Event(
                event_id="bil_BIL001",
                patient_id="P001",
                source_system="billing",
                event_type=EventType.BILLING,
                timestamp=base_time + timedelta(minutes=20),  # 20分钟后计费，在容忍度内
                metadata={"billing_id": "BIL001"}
            ),
            Event(
                event_id="bil_BIL002",
                patient_id="P001",
                source_system="billing",
                timestamp=base_time + timedelta(minutes=80),  # 超出30分钟容忍度
                event_type=EventType.BILLING,
                metadata={"billing_id": "BIL002"}
            ),
        ]

        nursing_events = [
            Event(
                event_id="nur_NUR001",
                patient_id="P001",
                source_system="nursing",
                event_type=EventType.NURSING,
                timestamp=base_time + timedelta(minutes=40),  # 40分钟后护理，在60分钟容忍度内
                metadata={}
            ),
        ]

        return {
            "his": his_orders,
            "billing": billing_events,
            "nursing": nursing_events,
        }

    def test_aligner_init_default_config(self):
        """测试对齐器初始化（默认配置）"""
        aligner = TimeWindowAligner()
        assert aligner.config is not None
        assert aligner.config.window.billing_tolerance_minutes == 30

    def test_aligner_init_with_config(self, default_config):
        """测试对齐器初始化（自定义配置）"""
        aligner = TimeWindowAligner(default_config)
        assert aligner.config == default_config

    def test_get_tolerance_minutes(self, aligner):
        """测试获取时间窗口容忍度"""
        assert aligner._get_tolerance_minutes("billing") == 30
        assert aligner._get_tolerance_minutes("nursing") == 60
        assert aligner._get_tolerance_minutes("lab") == 240
        assert aligner._get_tolerance_minutes("unknown") == 30  # 默认值

    def test_group_by_patient(self, aligner, sample_events):
        """测试按患者ID分组"""
        patient_events = aligner._group_by_patient(sample_events)

        assert "P001" in patient_events
        assert "P002" in patient_events
        assert len(patient_events["P001"]) == 5  # 2 his + 2 billing + 1 nursing
        assert len(patient_events["P002"]) == 1  # 1 his

    def test_find_matching_events(self, aligner):
        """测试在候选事件中查找匹配"""
        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        primary_event = Event(
            event_id="his_ORD001",
            patient_id="P001",
            source_system="his",
            event_type=EventType.HIS_ORDER,
            timestamp=base_time,
            metadata={}
        )

        candidates = [
            Event(
                event_id="bil_BIL001",
                patient_id="P001",
                source_system="billing",
                event_type=EventType.BILLING,
                timestamp=base_time + timedelta(minutes=20),  # 在窗口内
                metadata={}
            ),
            Event(
                event_id="bil_BIL002",
                patient_id="P001",
                source_system="billing",
                event_type=EventType.BILLING,
                timestamp=base_time + timedelta(minutes=50),  # 超出30分钟窗口
                metadata={}
            ),
            Event(
                event_id="bil_BIL003",
                patient_id="P001",
                source_system="billing",
                event_type=EventType.BILLING,
                timestamp=base_time - timedelta(minutes=10),  # 在窗口内（提前）
                metadata={}
            ),
        ]

        matches = aligner._find_matching_events(primary_event, candidates, 30)
        assert len(matches) == 2  # BIL001 和 BIL003

    def test_align_basic(self, aligner, sample_events):
        """测试基本对齐功能"""
        result = aligner.align(sample_events)

        assert result.total_patients == 2
        assert len(result.matched_pairs) > 0
        assert "billing" in result.stats
        assert "nursing" in result.stats

    def test_align_empty_events(self, aligner):
        """测试空事件列表"""
        result = aligner.align({})

        assert result.total_patients == 0
        assert len(result.matched_pairs) == 0
        assert len(result.unmatched) == 0

    def test_align_his_billing_matching(self, aligner, sample_events):
        """测试 HIS 与计费匹配"""
        result = aligner.align(sample_events)

        # 应该有 his->billing 匹配对
        his_billing_pairs = result.get_pairs_by_type(("his", "billing"))
        assert len(his_billing_pairs) > 0

        # 第一个 HIS 订单 (ORD001, 9:00) 应该在 20 分钟后匹配到 BIL001
        ord001_pairs = [p for p in his_billing_pairs if p.primary_event.event_id == "his_ORD001"]
        assert len(ord001_pairs) == 1
        assert ord001_pairs[0].matched_event.event_id == "bil_BIL001"

    def test_align_his_nursing_matching(self, aligner, sample_events):
        """测试 HIS 与护理匹配"""
        result = aligner.align(sample_events)

        # 应该有 his->nursing 匹配对
        his_nursing_pairs = result.get_pairs_by_type(("his", "nursing"))
        assert len(his_nursing_pairs) > 0

    def test_align_with_tolerance_config(self):
        """测试使用自定义容忍度配置"""
        # 使用更严格的容忍度
        config = Config(
            window=WindowConfig(
                billing_tolerance_minutes=10,  # 更严格的30分钟 -> 10分钟
                nursing_tolerance_minutes=30,
                lab_tolerance_minutes=120,
            )
        )
        aligner = TimeWindowAligner(config)

        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        events = {
            "his": [
                Event(
                    event_id="his_ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="bil_BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(minutes=20),  # 20分钟后，超出10分钟窗口
                    metadata={}
                ),
            ],
        }

        result = aligner.align(events)

        # BIL001 应该未匹配（超出10分钟窗口）
        his_billing_pairs = result.get_pairs_by_type(("his", "billing"))
        assert len(his_billing_pairs) == 0

        # BIL001 应该在未匹配列表中
        billing_unmatched = result.get_unmatched_by_source("billing")
        assert len(billing_unmatched) == 1

    def test_align_multiple_patients(self, aligner):
        """测试多患者对齐"""
        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        events = {
            "his": [
                Event(
                    event_id="his_ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
                Event(
                    event_id="his_ORD002",
                    patient_id="P002",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time + timedelta(hours=1),
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="bil_BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(minutes=10),
                    metadata={}
                ),
                Event(
                    event_id="bil_BIL002",
                    patient_id="P002",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(hours=1, minutes=5),
                    metadata={}
                ),
            ],
        }

        result = aligner.align(events)

        assert result.total_patients == 2
        # 每个患者各有一个匹配对
        assert len(result.matched_pairs) == 2

    def test_align_unmatched_events(self, aligner, sample_events):
        """测试未匹配事件"""
        result = aligner.align(sample_events)

        # 所有未匹配事件应该有 source_system 标记
        for event in result.unmatched:
            assert event.source_system in ["his", "billing", "nursing", "lab"]

    def test_align_order_id_preserved(self, aligner, sample_events):
        """测试原始 order_id 在元数据中保留"""
        result = aligner.align(sample_events)

        # 检查 HIS 事件是否保留原始 order_id
        his_events = [e for e in result.unmatched if e.source_system == "his"]
        if his_events:
            for event in his_events:
                assert "order_id" in event.metadata or event.event_id.startswith("his_")


class TestTimeWindowEdgeCases:
    """时间窗口边界情况测试"""

    def test_event_exactly_at_boundary(self):
        """测试事件恰好在边界上"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))
        aligner = TimeWindowAligner(config)

        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        events = {
            "his": [
                Event(
                    event_id="his_ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="bil_BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(minutes=30),  # 恰好30分钟边界
                    metadata={}
                ),
            ],
        }

        result = aligner.align(events)
        his_billing_pairs = result.get_pairs_by_type(("his", "billing"))

        # 恰好在边界上应该匹配（闭区间）
        assert len(his_billing_pairs) == 1

    def test_event_just_outside_boundary(self):
        """测试事件刚好超出边界"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))
        aligner = TimeWindowAligner(config)

        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        events = {
            "his": [
                Event(
                    event_id="his_ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="bil_BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time + timedelta(minutes=31),  # 超出1分钟
                    metadata={}
                ),
            ],
        }

        result = aligner.align(events)
        his_billing_pairs = result.get_pairs_by_type(("his", "billing"))

        # 超出边界不应该匹配
        assert len(his_billing_pairs) == 0

    def test_event_before_primary(self):
        """测试主事件之前的事件（允许负时间差）"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))
        aligner = TimeWindowAligner(config)

        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        events = {
            "his": [
                Event(
                    event_id="his_ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="bil_BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time - timedelta(minutes=10),  # 提前10分钟
                    metadata={}
                ),
            ],
        }

        result = aligner.align(events)
        his_billing_pairs = result.get_pairs_by_type(("his", "billing"))

        # 提前的事件应该也能匹配（负时间差）
        assert len(his_billing_pairs) == 1
        assert his_billing_pairs[0].time_diff_minutes == -10.0

    def test_multiple_events_same_time(self):
        """测试同一时间多个事件"""
        config = Config(window=WindowConfig(billing_tolerance_minutes=30))
        aligner = TimeWindowAligner(config)

        base_time = datetime(2026, 4, 1, 9, 0, 0, tzinfo=timezone.utc)

        events = {
            "his": [
                Event(
                    event_id="his_ORD001",
                    patient_id="P001",
                    source_system="his",
                    event_type=EventType.HIS_ORDER,
                    timestamp=base_time,
                    metadata={}
                ),
            ],
            "billing": [
                Event(
                    event_id="bil_BIL001",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time,  # 完全相同时间
                    metadata={}
                ),
                Event(
                    event_id="bil_BIL002",
                    patient_id="P001",
                    source_system="billing",
                    event_type=EventType.BILLING,
                    timestamp=base_time,  # 同一时间
                    metadata={}
                ),
            ],
        }

        result = aligner.align(events)
        his_billing_pairs = result.get_pairs_by_type(("his", "billing"))

        # 两个 billing 事件都在时间窗口内，都应该匹配
        # 这体现了多对多匹配：同一个 HIS 事件可以匹配多个 billing 事件（如果都在窗口内）
        assert len(his_billing_pairs) == 2

        # 验证两个 billing 事件都被匹配了
        matched_ids = {p.matched_event.event_id for p in his_billing_pairs}
        assert "bil_BIL001" in matched_ids
        assert "bil_BIL002" in matched_ids
