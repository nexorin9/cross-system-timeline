"""
护理记录数据加载器单元测试

测试 NursingLoader 类的各项功能
"""

import csv
import os
import tempfile
import pytest
from datetime import datetime, timezone

import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.loaders.nursing import NursingLoader
from src.models.event import Event, EventType


class TestNursingLoader:
    """NursingLoader 测试类"""

    @pytest.fixture
    def sample_csv(self):
        """创建临时测试 CSV 文件"""
        content = """patient_id,record_id,record_type,assessment_time,measure,vital_signs,nurse_id
P001,N00101,vital_signs,2026-04-01 08:05:00,体温测量,BP:120/80 HR:72 T:36.5,N001
P001,N00102,medication_admin,2026-04-01 08:30:00,口服药发放,血压正常,N002
P002,N00201,vital_signs,2026-04-01 09:00:00,血糖监测,GLU:6.2,N003
P002,N00202,nursing_care,2026-04-01 09:15:00,留置针护理,,N003
P003,N00301,surgery_record,2026-04-01 10:00:00,送手术室,,N004
P003,N00302,vital_signs,invalid_time,体温监测,,N004
P004,N00401,vital_signs,2026-04-01 10:45:00,血压监测,BP:130/85,N005"""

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
        return NursingLoader(sample_csv)

    def test_loader_init_valid_file(self, sample_csv):
        """测试加载器初始化（有效文件）"""
        loader = NursingLoader(sample_csv)
        assert loader.filepath.exists()

    def test_loader_init_invalid_file(self):
        """测试加载器初始化（无效文件）"""
        with pytest.raises(FileNotFoundError):
            NursingLoader("/nonexistent/path/nursing_records.csv")

    def test_parse_datetime_standard_format(self, loader):
        """测试标准格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 08:05:00")
        assert dt is not None
        assert dt.year == 2026
        assert dt.month == 4
        assert dt.day == 1
        assert dt.hour == 8
        assert dt.minute == 5
        assert dt.second == 0
        assert dt.tzinfo == timezone.utc

    def test_parse_datetime_no_seconds(self, loader):
        """测试无秒格式日期解析"""
        dt = loader._parse_datetime("2026-04-01 08:05")
        assert dt is not None
        assert dt.hour == 8
        assert dt.minute == 5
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
        # N00302 的 assessment_time 为 "invalid_time"，被过滤
        # 有效记录：N00101, N00102, N00201, N00202, N00301, N00401 (6条)
        assert len(events) == 6

    def test_load_event_types(self, loader):
        """测试事件类型正确"""
        events = loader.load()
        for event in events:
            assert isinstance(event, Event)
            assert event.event_type == EventType.NURSING
            assert event.source_system == "nursing"

    def test_load_timestamp_from_assessment_time(self, loader):
        """测试时间戳取自 assessment_time"""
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

        n00101_event = next((e for e in events if e.metadata.get("record_id") == "N00101"), None)
        assert n00101_event is not None
        # patient_id 在 Event 字段中，不在 metadata 中（避免与 to_event 参数冲突）
        assert n00101_event.patient_id == "P001"
        assert n00101_event.metadata["record_type"] == "vital_signs"
        assert n00101_event.metadata["measure"] == "体温测量"
        assert n00101_event.metadata["vital_signs"] == "BP:120/80 HR:72 T:36.5"
        assert n00101_event.metadata["nurse_id"] == "N001"

    def test_load_metadata_no_patient_id(self, loader):
        """测试 patient_id 不在 metadata 中"""
        events = loader.load()

        for event in events:
            # patient_id 应该在 Event 字段中，不在 metadata 中
            assert "patient_id" not in event.metadata
            assert event.patient_id in ["P001", "P002", "P003", "P004"]

    def test_event_id_format(self, loader):
        """测试事件 ID 格式"""
        events = loader.load()

        for event in events:
            assert event.event_id.startswith("nursing_")
            assert event.event_id == f"nursing_{event.metadata.get('record_id')}"

    def test_patient_id_in_event(self, loader):
        """测试患者 ID 在事件字段中"""
        events = loader.load()

        patient_ids = {e.patient_id for e in events}
        assert patient_ids == {"P001", "P002", "P003", "P004"}

    def test_record_type_variety(self, loader):
        """测试记录类型多样性"""
        events = loader.load()

        record_types = {e.metadata.get("record_type") for e in events}
        assert "vital_signs" in record_types
        assert "medication_admin" in record_types
        assert "nursing_care" in record_types
        assert "surgery_record" in record_types

    def test_load_with_real_data(self):
        """测试真实数据文件"""
        real_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "nursing_records.csv"
        )

        if os.path.exists(real_path):
            loader = NursingLoader(real_path)
            events = loader.load()

            assert isinstance(events, list)
            assert all(isinstance(e, Event) for e in events)
            assert all(e.event_type == EventType.NURSING for e in events)

            for i in range(len(events) - 1):
                assert events[i].timestamp <= events[i + 1].timestamp

            for event in events:
                assert "record_id" in event.metadata
                # patient_id 在 Event 字段中，不在 metadata 中
                assert "record_type" in event.metadata
                assert "assessment_time" in event.metadata
                assert "measure" in event.metadata
                assert "nurse_id" in event.metadata

    def test_load_with_different_filepath(self, sample_csv):
        """测试使用不同路径参数加载"""
        loader = NursingLoader(sample_csv)
        events = loader.load(filepath=sample_csv)
        assert len(events) == 6

    def test_get_stats(self, loader):
        """测试统计信息获取"""
        stats = loader.get_stats()
        assert "total" in stats
        assert "parse_errors" in stats
        assert stats["total"] == 7  # CSV 中共7条记录
        assert stats["parse_errors"] == 1  # N00302 时间无效

    def test_get_stats_with_real_data(self):
        """测试真实数据文件的统计信息"""
        real_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "data",
            "nursing_records.csv"
        )

        if os.path.exists(real_path):
            loader = NursingLoader(real_path)
            stats = loader.get_stats()

            assert stats["total"] > 0
            assert "parse_errors" in stats
            assert stats["parse_errors"] == 0  # 真实数据应该都能正常解析


if __name__ == "__main__":
    pytest.main([__file__, "-v"])