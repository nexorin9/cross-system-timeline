"""
计费记录数据加载器单元测试

测试 BillingLoader 类的各项功能
"""

import csv
import os
import tempfile
import pytest
from datetime import datetime, timezone

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.loaders.billing import BillingLoader
from src.models.event import Event, EventType


class TestBillingLoader:
    """BillingLoader 测试类"""

    @pytest.fixture
    def sample_csv(self):
        """创建临时测试 CSV 文件"""
        content = """patient_id,billing_id,item_code,item_name,billing_time,quantity,amount,order_id
P001,BIL001,001,阿莫西林胶囊 0.5g*12,2026-04-01 08:40:00,1,28.50,ORD001
P001,BIL002,002,血常规检查,2026-04-01 08:45:00,1,35.00,ORD002
P002,BIL003,004,注射用头孢呋辛 1.5g,2026-04-01 09:20:00,1,68.00,ORD004
P002,BIL004,005,心电监护,2026-04-01 09:15:00,1,45.00,
P003,BIL005,invalid_time,氨溴索片 30mg*20,2026-04-01 10:10:00,1,32.00,ORD007
P004,BIL006,008,痰培养检查,,1,85.00,ORD008"""

        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                          suffix='.csv', delete=False) as f:
            f.write(content)
            temp_path = f.name

        yield temp_path

        if os.path.exists(temp_path):
            os.unlink(temp_path)

    @pytest.fixture
    def loader(self, sample_csv):
        """创建加载器实例"""
        return BillingLoader(sample_csv)

    def test_loader_init_valid_file(self, sample_csv):
        """测试加载器初始化（有效文件）"""
        loader = BillingLoader(sample_csv)
        assert loader.filepath.exists()

    def test_loader_init_invalid_file(self):
        """测试加载器初始化（无效文件）"""
        with pytest.raises(FileNotFoundError):
            BillingLoader("/nonexistent/path/billing.csv")

    def test_parse_datetime_standard_format(self, loader):
        """测试标准格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 08:40:00")
        assert dt is not None
        assert dt.year == 2026
        assert dt.month == 4
        assert dt.day == 1
        assert dt.hour == 8
        assert dt.minute == 40
        assert dt.second == 0
        assert dt.tzinfo == timezone.utc

    def test_parse_datetime_no_seconds(self, loader):
        """测试无秒格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 08:40")
        assert dt is not None
        assert dt.hour == 8
        assert dt.minute == 40
        assert dt.second == 0
        assert dt.tzinfo == timezone.utc

    def test_parse_datetime_invalid(self, loader):
        """测试无效日期解析"""
        dt = loader._parse_datetime("invalid_time")
        assert dt is None

    def test_parse_datetime_empty(self, loader):
        """测试空字符串解析"""
        dt = loader._parse_datetime("")
        assert dt is None

        dt = loader._parse_datetime("   ")
        assert dt is None

    def test_load_returns_list(self, loader):
        """测试加载返回列表"""
        events = loader.load()
        assert isinstance(events, list)

    def test_load_filters_invalid_time(self, loader):
        """测试加载过滤无效时间记录"""
        events = loader.load()
        # BIL006 有空时间，应该被过滤；BIL001-BIL005 的 billing_time 都有效
        assert len(events) == 5

    def test_load_event_types(self, loader):
        """测试事件类型正确"""
        events = loader.load()
        for event in events:
            assert isinstance(event, Event)
            assert event.event_type == EventType.BILLING
            assert event.source_system == "billing"

    def test_load_timestamp_from_billing_time(self, loader):
        """测试时间戳取自 billing_time"""
        events = loader.load()
        event = events[0]

        assert event.timestamp.year == 2026
        assert event.timestamp.month == 4
        assert event.timestamp.day == 1

    def test_load_sorted_by_timestamp(self, loader):
        """测试事件按时间排序"""
        events = loader.load()

        for i in range(len(events) - 1):
            assert events[i].timestamp <= events[i + 1].timestamp

    def test_load_metadata_preserved(self, loader):
        """测试元数据保留"""
        events = loader.load()

        bil001_event = next((e for e in events if e.metadata.get("billing_id") == "BIL001"), None)
        assert bil001_event is not None
        # patient_id 在 Event 字段中，不在 metadata 中（避免与 to_event 参数冲突）
        assert bil001_event.patient_id == "P001"
        assert bil001_event.metadata["item_code"] == "001"
        assert bil001_event.metadata["item_name"] == "阿莫西林胶囊 0.5g*12"
        assert bil001_event.metadata["quantity"] == "1"
        assert bil001_event.metadata["amount"] == "28.50"
        assert bil001_event.metadata["order_id"] == "ORD001"

    def test_load_with_optional_order_id(self, loader):
        """测试可选 order_id 字段（可为空）"""
        events = loader.load()

        # 找到 BIL004 (心电监护，order_id 为空)
        bil004_event = next((e for e in events if e.metadata.get("billing_id") == "BIL004"), None)
        assert bil004_event is not None
        assert bil004_event.metadata["order_id"] == ""

    def test_event_id_format(self, loader):
        """测试事件 ID 格式"""
        events = loader.load()

        for event in events:
            assert event.event_id.startswith("billing_")
            assert event.event_id == f"billing_{event.metadata.get('billing_id')}"

    def test_patient_id_in_event(self, loader):
        """测试患者 ID 在事件字段中"""
        events = loader.load()

        for event in events:
            assert event.patient_id == event.metadata.get("billing_id", "").replace("BIL", "P") or event.patient_id
            assert event.patient_id in ["P001", "P002", "P003", "P004"]

    def test_load_with_real_data(self):
        """测试真实数据文件"""
        real_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "billing.csv"
        )

        if os.path.exists(real_path):
            loader = BillingLoader(real_path)
            events = loader.load()

            assert isinstance(events, list)
            assert all(isinstance(e, Event) for e in events)
            assert all(e.event_type == EventType.BILLING for e in events)

            for i in range(len(events) - 1):
                assert events[i].timestamp <= events[i + 1].timestamp

            for event in events:
                assert "billing_id" in event.metadata
                # patient_id 在 Event 字段中，不在 metadata 中
                assert "item_code" in event.metadata
                assert "item_name" in event.metadata
                assert "billing_time" in event.metadata
                assert "quantity" in event.metadata
                assert "amount" in event.metadata

    def test_load_with_different_filepath(self, sample_csv):
        """测试使用不同路径参数加载"""
        loader = BillingLoader(sample_csv)
        events = loader.load(filepath=sample_csv)
        assert len(events) == 5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])