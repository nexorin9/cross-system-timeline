"""
HIS 医嘱数据加载器单元测试

测试 HisOrdersLoader 类的各项功能
"""

import csv
import os
import tempfile
import pytest
from datetime import datetime, timezone

# 确保 src 在路径中
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.loaders.his_orders import HisOrdersLoader
from src.models.event import Event, EventType


class TestHisOrdersLoader:
    """HisOrdersLoader 测试类"""

    @pytest.fixture
    def sample_csv(self):
        """创建临时测试 CSV 文件"""
        content = """patient_id,order_id,order_type,item_name,dept,open_time,exec_time,status
P001,ORD001,门诊,阿莫西林胶囊 0.5g*12,呼吸内科,2026-04-01 08:30:00,2026-04-01 08:35:00,已完成
P001,ORD002,门诊,血常规检查,检验科,2026-04-01 08:32:00,2026-04-01 08:40:00,已完成
P002,ORD003,住院,注射用头孢呋辛 1.5g,心内科,2026-04-01 09:00:00,2026-04-01 09:15:00,已完成
P002,ORD004,住院,心电监护,心内科,2026-04-01 09:05:00,2026-04-01 09:10:00,未完成
P003,ORD005,门诊,氨溴索片 30mg*20,呼吸内科,2026-04-01 10:00:00,2026-04-01 10:05:00,已完成
P004,ORD006,住院,异常时间测试,测试科,2026-04-01 10:00:00,invalid_time,已完成
P005,ORD007,住院,缺少时间,测试科,,2026-04-01 10:00:00,已完成"""

        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8',
                                          suffix='.csv', delete=False) as f:
            f.write(content)
            temp_path = f.name

        yield temp_path

        # 清理
        if os.path.exists(temp_path):
            os.unlink(temp_path)

    @pytest.fixture
    def loader(self, sample_csv):
        """创建加载器实例"""
        return HisOrdersLoader(sample_csv)

    def test_loader_init_valid_file(self, sample_csv):
        """测试加载器初始化（有效文件）"""
        loader = HisOrdersLoader(sample_csv)
        assert loader.filepath.exists()

    def test_loader_init_invalid_file(self):
        """测试加载器初始化（无效文件）"""
        with pytest.raises(FileNotFoundError):
            HisOrdersLoader("/nonexistent/path/file.csv")

    def test_parse_datetime_standard_format(self, loader):
        """测试标准格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 08:30:00")
        assert dt is not None
        assert dt.year == 2026
        assert dt.month == 4
        assert dt.day == 1
        assert dt.hour == 8
        assert dt.minute == 30
        assert dt.second == 0
        assert dt.tzinfo == timezone.utc

    def test_parse_datetime_no_seconds(self, loader):
        """测试无秒格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 08:30")
        assert dt is not None
        assert dt.hour == 8
        assert dt.minute == 30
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

    def test_is_completed(self, loader):
        """测试状态判断"""
        assert loader._is_completed("已完成") is True
        assert loader._is_completed("已执行") is True
        assert loader._is_completed("完成") is True
        assert loader._is_completed("未完成") is False
        assert loader._is_completed("进行中") is False
        assert loader._is_completed("") is False

    def test_load_returns_list(self, loader):
        """测试加载返回列表"""
        events = loader.load()
        assert isinstance(events, list)

    def test_load_filters_incomplete(self, loader):
        """测试加载过滤未完成医嘱"""
        events = loader.load()
        # P002 的 ORD004 状态为"未完成"，应该被过滤
        assert len(events) == 5  # 7条记录，2条被过滤（1条未完成 + 1条时间无效 + 1条时间缺失）

    def test_load_event_types(self, loader):
        """测试事件类型正确"""
        events = loader.load()
        for event in events:
            assert isinstance(event, Event)
            assert event.event_type == EventType.HIS_ORDER
            assert event.source_system == "his"

    def test_load_timestamp_from_exec_time(self, loader):
        """测试时间戳取自 exec_time"""
        events = loader.load()
        event = events[0]  # 第一个事件

        # 应该是 2026-04-01 08:35:00 UTC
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

        # 找到 ORD001 的事件
        ord001_event = next((e for e in events if e.metadata.get("order_id") == "ORD001"), None)
        assert ord001_event is not None
        assert ord001_event.metadata["patient_id"] == "P001"
        assert ord001_event.metadata["order_type"] == "门诊"
        assert ord001_event.metadata["item_name"] == "阿莫西林胶囊 0.5g*12"
        assert ord001_event.metadata["dept"] == "呼吸内科"
        assert ord001_event.metadata["open_time"] == "2026-04-01 08:30:00"
        assert ord001_event.metadata["exec_time"] == "2026-04-01 08:35:00"

    def test_get_stats(self, loader):
        """测试统计信息"""
        stats = loader.get_stats()

        # 7条记录中，6条状态为"已完成"（ORD001,ORD002,ORD003,ORD005,ORD006,ORD007）
        # 1条状态为"未完成"（ORD004）被跳过
        # parse_errors只统计exec_time解析失败：ORD006的exec_time="invalid_time"
        # ORD007的exec_time是有效的，只是open_time为空
        assert stats["total"] == 7
        assert stats["completed"] == 6  # 已完成记录数（按状态筛选，不按时间）
        assert stats["skipped"] == 1  # 未完成记录
        assert stats["parse_errors"] == 1  # invalid_time（ORD006）

    def test_load_with_real_data(self):
        """测试真实数据文件"""
        real_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "his_orders.csv"
        )

        if os.path.exists(real_path):
            loader = HisOrdersLoader(real_path)
            events = loader.load()

            # 验证返回类型
            assert isinstance(events, list)
            assert all(isinstance(e, Event) for e in events)

            # 验证事件类型
            assert all(e.event_type == EventType.HIS_ORDER for e in events)

            # 验证时间排序
            for i in range(len(events) - 1):
                assert events[i].timestamp <= events[i + 1].timestamp

            # 验证元数据
            for event in events:
                assert "order_id" in event.metadata
                assert "patient_id" in event.metadata
                assert "order_type" in event.metadata
                assert "item_name" in event.metadata

    def test_event_id_format(self, loader):
        """测试事件 ID 格式"""
        events = loader.load()

        for event in events:
            assert event.event_id.startswith("his_")
            assert event.event_id == f"his_{event.metadata.get('order_id')}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])