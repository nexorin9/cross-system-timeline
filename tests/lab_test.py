"""
检验结果数据加载器单元测试

测试 LabLoader 类的各项功能
"""

import csv
import os
import tempfile
import pytest
from datetime import datetime, timezone

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.loaders.lab import LabLoader
from src.models.event import Event, EventType


class TestLabLoader:
    """LabLoader 测试类"""

    @pytest.fixture
    def sample_csv(self):
        """创建临时测试 CSV 文件"""
        content = """patient_id,test_id,test_item,specimen_type,collect_time,report_time,result_value,ref_range,abnormal_flag
P001,L001,血常规-白细胞计数,全血,2026-04-01 08:40:00,2026-04-01 09:15:00,"12.5×10^9/L","4.0-10.0×10^9/L",H
P001,L002,血常规-红细胞计数,全血,2026-04-01 08:40:00,2026-04-01 09:15:00,"4.2×10^12/L","3.5-5.5×10^12/L",N
P002,L003,生化全套-谷丙转氨酶,血清,2026-04-01 09:30:00,2026-04-01 10:45:00,"78U/L","0-40U/L",H
P002,L004,生化全套-空腹血糖,血清,2026-04-01 09:30:00,2026-04-01 10:45:00,"5.2mmol/L","3.9-6.1mmol/L",N
P003,L005,血糖监测(空腹)-空腹血糖,血清,2026-04-01 11:40:00,2026-04-01 11:50:00,"7.8mmol/L","3.9-6.1mmol/L",H
P004,L006,腰椎X线-正侧位,X线,2026-04-01 11:30:00,2026-04-01 12:00:00,腰椎退行性改变,未见明显异常,H
P005,L007,无效时间记录,血清,2026-04-01 09:30:00,invalid_time,5.2mmol/L,3.9-6.1mmol/L,N
P006,L008,空腹血糖,血清,,2026-04-01 11:50:00,6.5mmol/L,3.9-6.1mmol/L,H"""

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
        return LabLoader(sample_csv)

    def test_loader_init_valid_file(self, sample_csv):
        """测试加载器初始化（有效文件）"""
        loader = LabLoader(sample_csv)
        assert loader.filepath.exists()

    def test_loader_init_invalid_file(self):
        """测试加载器初始化（无效文件）"""
        with pytest.raises(FileNotFoundError):
            LabLoader("/nonexistent/path/lab_results.csv")

    def test_parse_datetime_standard_format(self, loader):
        """测试标准格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 09:15:00")
        assert dt is not None
        assert dt.year == 2026
        assert dt.month == 4
        assert dt.day == 1
        assert dt.hour == 9
        assert dt.minute == 15
        assert dt.second == 0
        assert dt.tzinfo == timezone.utc

    def test_parse_datetime_no_seconds(self, loader):
        """测试无秒格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 09:15")
        assert dt is not None
        assert dt.hour == 9
        assert dt.minute == 15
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
        # L007 有无效 report_time，被过滤
        # L008 有空 collect_time（但 report_time 有效），被加载
        # 应该加载 7 条记录（L001-L006, L008）
        assert len(events) == 7

    def test_load_event_types(self, loader):
        """测试事件类型正确"""
        events = loader.load()
        for event in events:
            assert isinstance(event, Event)
            assert event.event_type == EventType.LAB
            assert event.source_system == "lab"

    def test_load_timestamp_from_report_time(self, loader):
        """测试时间戳取自 report_time"""
        events = loader.load()

        # L001 和 L002 的 report_time 都是 2026-04-01 09:15:00
        l001_event = next((e for e in events if e.metadata.get("test_id") == "L001"), None)
        assert l001_event is not None
        assert l001_event.timestamp.year == 2026
        assert l001_event.timestamp.month == 4
        assert l001_event.timestamp.day == 1
        assert l001_event.timestamp.hour == 9
        assert l001_event.timestamp.minute == 15

    def test_load_sorted_by_timestamp(self, loader):
        """测试事件按时间排序"""
        events = loader.load()

        for i in range(len(events) - 1):
            assert events[i].timestamp <= events[i + 1].timestamp

    def test_load_metadata_preserved(self, loader):
        """测试元数据保留"""
        events = loader.load()

        l001_event = next((e for e in events if e.metadata.get("test_id") == "L001"), None)
        assert l001_event is not None
        # patient_id 在 Event 字段中，不在 metadata 中（避免与 to_event 参数冲突）
        assert l001_event.patient_id == "P001"
        assert l001_event.metadata["test_item"] == "血常规-白细胞计数"
        assert l001_event.metadata["specimen_type"] == "全血"
        assert l001_event.metadata["result_value"] == "12.5×10^9/L"
        assert l001_event.metadata["ref_range"] == "4.0-10.0×10^9/L"
        assert l001_event.metadata["abnormal_flag"] == "H"

    def test_load_patient_id_not_in_metadata(self, loader):
        """测试 patient_id 不在 metadata 中（避免与 to_event 参数冲突）"""
        events = loader.load()

        for event in events:
            # patient_id 应该在 Event 字段中，不应该在 metadata 中
            assert "patient_id" not in event.metadata
            assert event.patient_id in ["P001", "P002", "P003", "P004", "P005", "P006"]

    def test_event_id_format(self, loader):
        """测试事件 ID 格式"""
        events = loader.load()

        for event in events:
            assert event.event_id.startswith("lab_")
            assert event.event_id == f"lab_{event.metadata.get('test_id')}"

    def test_abnormal_flags_preserved(self, loader):
        """测试异常标志保留"""
        events = loader.load()

        # L001, L003, L005, L006, L008 是 H（异常）
        abnormal_events = [e for e in events if e.metadata.get("abnormal_flag") == "H"]
        assert len(abnormal_events) == 5

        # L002, L004 是 N（正常）
        normal_events = [e for e in events if e.metadata.get("abnormal_flag") == "N"]
        assert len(normal_events) == 2

    def test_collect_time_in_metadata(self, loader):
        """测试采样时间在 metadata 中"""
        events = loader.load()

        l001_event = next((e for e in events if e.metadata.get("test_id") == "L001"), None)
        assert l001_event is not None
        assert l001_event.metadata["collect_time"] == "2026-04-01 08:40:00"

    def test_load_with_real_data(self):
        """测试真实数据文件"""
        real_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "lab_results.csv"
        )

        if os.path.exists(real_path):
            loader = LabLoader(real_path)
            events = loader.load()

            assert isinstance(events, list)
            assert all(isinstance(e, Event) for e in events)
            assert all(e.event_type == EventType.LAB for e in events)

            for i in range(len(events) - 1):
                assert events[i].timestamp <= events[i + 1].timestamp

            for event in events:
                assert "test_id" in event.metadata
                # patient_id 在 Event 字段中，不在 metadata 中
                assert "patient_id" not in event.metadata
                assert "test_item" in event.metadata
                assert "specimen_type" in event.metadata
                assert "collect_time" in event.metadata
                assert "report_time" in event.metadata
                assert "result_value" in event.metadata
                assert "ref_range" in event.metadata
                assert "abnormal_flag" in event.metadata

    def test_load_with_different_filepath(self, sample_csv):
        """测试使用不同路径参数加载"""
        loader = LabLoader(sample_csv)
        events = loader.load(filepath=sample_csv)
        assert len(events) == 7

    def test_get_stats(self, loader):
        """测试统计信息"""
        stats = loader.get_stats()

        assert stats["total"] == 8
        assert stats["parse_errors"] == 1  # L007
        assert stats["abnormal_count"] == 5  # L001, L003, L005, L006, L008

    def test_get_stats_with_real_data(self):
        """测试真实数据文件的统计信息"""
        real_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "lab_results.csv"
        )

        if os.path.exists(real_path):
            loader = LabLoader(real_path)
            stats = loader.get_stats()

            assert "total" in stats
            assert "parse_errors" in stats
            assert "abnormal_count" in stats
            assert stats["total"] > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])