"""
CLI 导出功能测试 - CLI Export Tests

测试 CLI 的 CSV/JSON/HTML 导出功能
"""

import csv
import json
import os
import tempfile
from datetime import datetime
from io import StringIO
from pathlib import Path

import pytest

from src.models.event import Event, EventType
from src.engine.anomaly import Anomaly, AnomalyType
from src.engine.report import ReportGenerator


# ============ Fixtures ============

@pytest.fixture
def sample_anomalies():
    """创建示例异常列表用于测试"""
    event1 = Event(
        event_id="ORD001",
        patient_id="P001",
        source_system="his",
        event_type=EventType.HIS_ORDER,
        timestamp=datetime(2026, 4, 1, 9, 0, 0),
        metadata={"item_name": "胃镜检查"},
    )
    event2 = Event(
        event_id="BIL001",
        patient_id="P001",
        source_system="billing",
        event_type=EventType.BILLING,
        timestamp=datetime(2026, 4, 1, 8, 30, 0),  # 早于医嘱，矛盾
        metadata={"item_name": "胃镜检查费用"},
    )
    event3 = Event(
        event_id="ORD002",
        patient_id="P002",
        source_system="his",
        event_type=EventType.HIS_ORDER,
        timestamp=datetime(2026, 4, 1, 10, 0, 0),
        metadata={"item_name": "血常规"},
    )
    event4 = Event(
        event_id="BIL002",
        patient_id="P002",
        source_system="billing",
        event_type=EventType.BILLING,
        timestamp=datetime(2026, 4, 1, 12, 0, 0),  # 延迟2小时
        metadata={"item_name": "挂号费"},
    )

    return [
        Anomaly(
            type=AnomalyType.CONTRADICTION,
            patient_id="P001",
            event_pair=(event1, event2),
            time_diff=-30.0,
            severity=7,
            description="计费时间早于医嘱开立时间，存在时间矛盾",
            system_pair=("his", "billing"),
        ),
        Anomaly(
            type=AnomalyType.DELAY,
            patient_id="P002",
            event_pair=(event3, event4),
            time_diff=120.0,
            severity=3,
            description="计费时间延迟超过容忍度",
            system_pair=("his", "billing"),
        ),
    ]


@pytest.fixture
def empty_anomalies():
    """空异常列表"""
    return []


# ============ CSV Export Tests ============

class TestCSVExport:
    """CSV 导出功能测试"""

    def test_csv_export_to_file(self, sample_anomalies, tmp_path):
        """测试 CSV 导出到文件"""
        from cli.main import output_csv

        output_path = tmp_path / "anomalies.csv"
        generator = ReportGenerator()
        # 使用 mock alignment_result
        mock_alignment_result = type('obj', (object,), {
            'total_patients': 2,
            'matched_pairs': 10,
            'unmatched': [],
        })()

        output_csv(sample_anomalies, mock_alignment_result, str(output_path))

        assert output_path.exists()

        # 验证 CSV 内容
        with open(output_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert len(rows) == 2
        # 验证第一行是 CONTRADICTION
        assert rows[0]["type"] == "contradiction"
        assert rows[0]["patient_id"] == "P001"
        assert rows[0]["severity"] == "7"
        assert rows[0]["time_diff_minutes"] == "-30.0"
        # 验证第二行是 DELAY
        assert rows[1]["type"] == "delay"
        assert rows[1]["patient_id"] == "P002"

    def test_csv_export_headers(self, sample_anomalies, tmp_path):
        """测试 CSV 导出包含正确的表头"""
        from cli.main import output_csv

        output_path = tmp_path / "anomalies.csv"
        mock_alignment_result = type('obj', (object,), {
            'total_patients': 2,
            'matched_pairs': 10,
            'unmatched': [],
        })()

        output_csv(sample_anomalies, mock_alignment_result, str(output_path))

        with open(output_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames

        expected_headers = [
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
        for h in expected_headers:
            assert h in headers

    def test_csv_export_console(self, sample_anomalies, capsys):
        """测试 CSV 导出到控制台"""
        from cli.main import output_csv

        mock_alignment_result = type('obj', (object,), {
            'total_patients': 2,
            'matched_pairs': 10,
            'unmatched': [],
        })()

        output_csv(sample_anomalies, mock_alignment_result, None)

        captured = capsys.readouterr()
        # 验证包含 CSV 内容
        assert "type,type_label,patient_id" in captured.out
        assert "contradiction" in captured.out
        assert "P001" in captured.out

    def test_csv_export_empty_anomalies(self, empty_anomalies, capsys):
        """测试空异常列表导出"""
        from cli.main import output_csv

        mock_alignment_result = type('obj', (object,), {
            'total_patients': 0,
            'matched_pairs': 0,
            'unmatched': [],
        })()

        output_csv(empty_anomalies, mock_alignment_result, None)

        captured = capsys.readouterr()
        assert "无异常数据" in captured.out

    def test_csv_export_system_pair_format(self, sample_anomalies, tmp_path):
        """测试 system_pair 字段格式为 '->' 连接"""
        from cli.main import output_csv

        output_path = tmp_path / "anomalies.csv"
        mock_alignment_result = type('obj', (object,), {
            'total_patients': 2,
            'matched_pairs': 10,
            'unmatched': [],
        })()

        output_csv(sample_anomalies, mock_alignment_result, str(output_path))

        with open(output_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        assert rows[0]["system_pair"] == "his->billing"

    def test_csv_export_event_details(self, sample_anomalies, tmp_path):
        """测试事件详情字段正确展开"""
        from cli.main import output_csv

        output_path = tmp_path / "anomalies.csv"
        mock_alignment_result = type('obj', (object,), {
            'total_patients': 2,
            'matched_pairs': 10,
            'unmatched': [],
        })()

        output_csv(sample_anomalies, mock_alignment_result, str(output_path))

        with open(output_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            rows = list(reader)

        # 验证主事件详情
        assert rows[0]["primary_event_id"] == "ORD001"
        assert rows[0]["primary_event_system"] == "his"
        # 验证匹配事件详情
        assert rows[0]["matched_event_id"] == "BIL001"
        assert rows[0]["matched_event_system"] == "billing"


class TestCLIFormatArgument:
    """CLI format 参数测试"""

    def test_csv_format_in_choices(self):
        """测试 csv 格式已添加到 --format 选项"""
        from cli.main import create_parser

        parser = create_parser()
        args = parser.parse_args(["--data-dir", "data/", "--format", "csv"])
        assert args.format == "csv"

    def test_all_formats_available(self):
        """测试所有格式选项可用"""
        from cli.main import create_parser

        parser = create_parser()

        for fmt in ["text", "json", "html", "csv"]:
            args = parser.parse_args(["--data-dir", "data/", "--format", fmt])
            assert args.format == fmt
